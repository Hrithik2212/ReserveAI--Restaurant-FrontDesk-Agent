"""Unit tests for Hermes-ported cross-model compatibility and IST timestamps."""

from __future__ import annotations

import copy
import json
import pathlib
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from agent.compat import (
    IST,
    annotate_message_timestamps,
    coerce_ist_iso,
    coerce_tool_name,
    normalize_tool_schemas,
    project_messages_for_route,
    repair_tool_call_arguments,
    sanitize_api_messages,
    strip_interrupted_and_dangling_tool_tails,
    tool_history_for_request,
    uniquify_tool_call_ids,
)
from agent.prompts.context import build_messages
from agent.prompts.orchestrator import PolicyOrchestrator
from agent.prompts.policy import TriggerType
from providers import get_provider_profile
from tools.schemas import TOOL_SCHEMAS


def _assert_no_bad_schema_nodes(node, path="$"):
    if isinstance(node, list):
        for i, item in enumerate(node):
            _assert_no_bad_schema_nodes(item, f"{path}[{i}]")
        return
    if not isinstance(node, dict):
        return
    assert "$defs" not in node and "definitions" not in node, f"leftover $defs at {path}"
    assert "$ref" not in node, f"unresolved $ref at {path}"
    assert "title" not in node, f"leftover title at {path}"
    if node.get("type") == "object":
        assert isinstance(node.get("required"), list), f"missing required array at {path}"
        props = node.get("properties") or {}
        for r in node["required"]:
            assert r in props, f"dangling required {r} at {path}"
    if "anyOf" in node:
        assert not any(isinstance(b, dict) and b.get("type") == "null" for b in node["anyOf"]), (
            f"null branch remained in anyOf at {path}"
        )
    for k, v in node.items():
        if k == "properties" and isinstance(v, dict):
            # Inside `properties`, keys are parameter names (e.g. issue_offer's `title` arg).
            for prop_name, prop_schema in v.items():
                _assert_no_bad_schema_nodes(prop_schema, f"{path}.properties.{prop_name}")
        else:
            _assert_no_bad_schema_nodes(v, f"{path}.{k}")


def test_normalize_all_pydantic_v2_tool_schemas():
    original = copy.deepcopy(TOOL_SCHEMAS)
    norm = normalize_tool_schemas(TOOL_SCHEMAS)
    assert norm is not None and len(norm) == len(TOOL_SCHEMAS)
    for sc in norm:
        _assert_no_bad_schema_nodes(sc["function"]["parameters"], sc["function"]["name"])
    # Canonical TOOL_SCHEMAS must never be mutated.
    assert TOOL_SCHEMAS == original


def test_repair_malformed_tool_call_arguments():
    assert repair_tool_call_arguments("") == "{}"
    assert repair_tool_call_arguments("None") == "{}"
    assert json.loads(repair_tool_call_arguments('{"a": 1, "b": 2,}')) == {"a": 1, "b": 2}
    # Truncated nested JSON
    repaired = repair_tool_call_arguments('{"items": [{"n": 1}, {"n": 2')
    assert json.loads(repaired) == {"items": [{"n": 1}, {"n": 2}]}
    # Misnested closer
    repaired2 = repair_tool_call_arguments('{"a": [{"b": 1}}')
    assert json.loads(repaired2) == {"a": [{"b": 1}]}
    # Delimiter inside string must not confuse stack
    repaired3 = repair_tool_call_arguments('{"code": "}"')
    assert json.loads(repaired3) == {"code": "}"}
    # Unterminated string -> safe fallback
    assert repair_tool_call_arguments('{"x": "unterminated') == "{}"


def test_coerce_tool_name():
    assert coerce_tool_name("search_restaurants") == "search_restaurants"
    assert coerce_tool_name("multi_tool_use.parallel") == "multi_tool_use_parallel"
    assert coerce_tool_name("!!!", fallback="bad") == "bad"
    assert len(coerce_tool_name("a" * 100)) == 64


def test_sanitize_colliding_ids_orphans_and_missing_results():
    messages = [
        {"role": "tool", "tool_call_id": "orphan", "name": "x", "content": "{}"},
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "call_0", "type": "function", "function": {"name": "search_restaurants", "arguments": '{"city":"Bengaluru",}'}},
                {"id": "call_missing", "type": "function", "function": {"name": "get_booking", "arguments": "{}"}},
            ],
        },
        {"role": "tool", "tool_call_id": "wrong_id", "name": "wrong_name", "content": '{"ok": true}'},
        {"role": "user", "content": "and now?"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": "call_0", "type": "function", "function": {"name": "check_availability", "arguments": "{}"}},
            ],
        },
        {"role": "tool", "tool_call_id": "call_0", "name": "check_availability", "content": {"ok": True}},
        {"role": "assistant", "content": "Done.", "tool_calls": []},
    ]

    cleaned = sanitize_api_messages(messages)
    assert cleaned[0]["role"] == "user"  # orphan dropped
    assert "tool_calls" not in cleaned[-1]  # empty tool_calls dropped

    # Both assistant tool_call turns must have unique IDs across the transcript.
    all_tc_ids = [
        tc["id"]
        for m in cleaned
        if m.get("role") == "assistant"
        for tc in (m.get("tool_calls") or [])
    ]
    assert len(all_tc_ids) == len(set(all_tc_ids)) == 3
    # First call matched positionally & realigned name; second synthesized stub.
    assert cleaned[2]["role"] == "tool" and cleaned[2]["name"] == "search_restaurants"
    assert cleaned[2]["tool_call_id"] == cleaned[1]["tool_calls"][0]["id"]
    assert cleaned[3]["role"] == "tool" and cleaned[3]["name"] == "get_booking"
    assert "unavailable" in cleaned[3]["content"]
    # Second assistant tool call's dict content serialized cleanly to str.
    assert isinstance(cleaned[6]["content"], str)


def test_strip_dangling_tail_and_uniquify():
    hist = [
        {"role": "tool", "tool_call_id": "lead", "name": "a", "content": "{}"},
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "call_0", "type": "function", "function": {"name": "a", "arguments": "{}"}}]},
    ]
    stripped = strip_interrupted_and_dangling_tool_tails(hist)
    assert len(stripped) == 1 and stripped[0]["role"] == "user"

    uniq = uniquify_tool_call_ids(
        [{"id": "call_0|sig123", "type": "function", "function": {"name": "x", "arguments": "{}"}}],
        taken={"call_0"},
    )
    assert uniq[0]["id"] == "call_0_2"


def test_cross_model_projection_gemini_to_openai_to_openrouter_to_gemini():
    canonical = [
        {"role": "system", "content": "Static policy"},
        {"role": "system", "content": "Dynamic context"},
        {"role": "user", "content": "Book Indiranagar", "timestamp": "2026-12-19T16:30:00+05:30"},
        {
            "role": "assistant",
            "content": None,
            "reasoning_content": "thinking...",
            "timestamp": "2026-12-19T16:30:02+05:30",
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "extra_content": {"google": {"thought_signature": "sig_abc"}},
                    "status": "completed",
                    "function": {"name": "search_restaurants", "arguments": '{"area":"Indiranagar"}'},
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "name": "search_restaurants",
            "content": '{"ok": true, "data": {"venues": []}}',
            "timestamp": "2026-12-19T16:30:03+05:30",
        },
        {"role": "assistant", "content": "Found it!", "timestamp": "2026-12-19T16:30:04+05:30"},
    ]
    snapshot = copy.deepcopy(canonical)

    gemini_prof = get_provider_profile("gemini")
    groq_prof = get_provider_profile("openai-compatible")
    or_prof = get_provider_profile("openrouter")
    tools = [{"type": "function", "function": {"name": "search_restaurants", "parameters": {"type": "object", "properties": {}, "required": []}}}]

    # 1. Groq (OpenAI-compat): strips thought_signature, status, reasoning_content, merges system, prefixes IST timestamps.
    p_groq = project_messages_for_route(
        canonical,
        profile=groq_prof,
        model="llama-3.1-8b-instant",
        base_url="https://api.groq.com/openai/v1",
        tools=tools,
    )
    assert p_groq[0]["role"] == "system" and p_groq[1]["role"] == "user"
    assert p_groq[1]["content"].startswith("[2026-12-19 16:30 IST] Book Indiranagar")
    assert "timestamp" not in p_groq[1]
    assert "extra_content" not in p_groq[2]["tool_calls"][0]
    assert "status" not in p_groq[2]["tool_calls"][0]
    assert "reasoning_content" not in p_groq[2]
    assert p_groq[3]["content"] == '{"ok": true, "data": {"venues": []}}'  # tool JSON untouched
    assert p_groq[4]["content"].startswith("[2026-12-19 16:30 IST] Found it!")

    # 2. OpenRouter Claude: merges system, strips extra_content.
    p_or = project_messages_for_route(
        canonical,
        profile=or_prof,
        model="anthropic/claude-sonnet-4.6",
        base_url="https://openrouter.ai/api/v1",
        tools=tools,
    )
    assert p_or[0]["role"] == "system" and "Static policy" in p_or[0]["content"] and "Dynamic context" in p_or[0]["content"]
    assert "extra_content" not in p_or[2]["tool_calls"][0]

    # 3. Back to Gemini 2.5+ (canonical history untouched!).
    p_gem = project_messages_for_route(
        canonical,
        profile=gemini_prof,
        model="gemini-3.0-pro",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        tools=tools,
    )
    assert p_gem[2]["role"] == "user"  # 2 separate system messages preserved for caching
    assert p_gem[3]["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig_abc"

    # Canonical input must be completely untouched.
    assert canonical == snapshot


def test_tools_free_flattening_for_humanizer():
    msgs = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "search_restaurants", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "c1", "name": "search_restaurants", "content": '{"ok":true}'},
    ]
    flat = tool_history_for_request(msgs, tools=None)
    assert all(m["role"] != "tool" and not m.get("tool_calls") for m in flat)
    assert flat[1]["role"] == "assistant" and "search_restaurants" in flat[1]["content"]
    assert flat[2]["role"] == "assistant" and '{"ok":true}' in flat[2]["content"]


def test_timestamp_annotation_idempotent_and_ist_coercion():
    utc_dt = datetime(2026, 12, 19, 11, 0, tzinfo=timezone.utc)
    iso = coerce_ist_iso(utc_dt)
    assert iso.endswith("+05:30") and "16:30:00" in iso

    msgs = [
        {"role": "system", "content": "sys", "timestamp": iso},
        {"role": "user", "content": "hello", "timestamp": iso},
        {"role": "tool", "name": "t", "tool_call_id": "c1", "content": '{"ok":true}', "timestamp": iso},
        {"role": "assistant", "content": "hi there", "timestamp": iso},
    ]
    once = annotate_message_timestamps(msgs)
    twice = annotate_message_timestamps(once)
    assert once[0]["content"] == "sys"
    assert once[1]["content"] == "[2026-12-19 16:30 IST] hello"
    assert once[2]["content"] == '{"ok":true}'
    assert once[3]["content"] == "[2026-12-19 16:30 IST] hi there"
    assert twice[1]["content"] == once[1]["content"]  # idempotent!


def test_orchestrator_stamps_timestamps_and_build_messages_prefixes_history():
    captured_msgs = []

    class _CaptureLLM:
        def chat(self, messages, tools=None):
            captured_msgs.append(messages)
            return {"role": "assistant", "content": "Happy to help with that!"}

    orch = PolicyOrchestrator(llm_client=_CaptureLLM())
    res = orch.run_turn(
        "Table for 2 tonight?",
        user_timestamp="2026-12-19T16:35:00+05:30",
        history=[{"role": "user", "content": "Hey", "timestamp": "2026-12-19T16:34:00+05:30"}],
    )
    assert res.user_timestamp.startswith("2026-12-19T16:35:00")
    assert res.assistant_timestamp.endswith("+05:30")
    assert len(res.turn_messages) == 1 and res.turn_messages[0]["timestamp"] == res.assistant_timestamp
    sent = captured_msgs[0]
    user_msgs = [m for m in sent if m["role"] == "user"]
    assert user_msgs[0]["content"].startswith("[2026-12-19 16:34 IST] Hey")
    assert user_msgs[1]["content"].startswith("[2026-12-19 16:35 IST] Table for 2 tonight?")

    built = build_messages(
        mode="concierge",
        history=[{"role": "assistant", "content": "Welcome back", "timestamp": datetime(2026, 12, 19, 17, 0, tzinfo=IST).isoformat()}],
    )
    assert built[-1]["content"].startswith("[2026-12-19 17:00 IST] Welcome back")
