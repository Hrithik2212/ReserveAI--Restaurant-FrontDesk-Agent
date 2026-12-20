"""Offline unit tests for dual-mode prompts, policy, router, context, humanizer, and orchestrator."""

from __future__ import annotations

import json
import pathlib
import sys
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from agent.prompts.context import (
    IST,
    HandoffEnvelope,
    PeerCardContext,
    SessionStateContext,
    TurnEnvelope,
    build_messages,
    compact_history,
    load_humanizer_prompt,
    load_system_prompt,
)
from agent.prompts.humanizer import (
    humanize_reply,
    split_into_bubbles,
    verify_fact_preservation,
)
from agent.prompts.orchestrator import PolicyOrchestrator
from agent.prompts.policy import (
    CONTROL_TOOL_SCHEMAS,
    MODE_TOOL_ALLOWLIST,
    RequestCategory,
    TriggerType,
    effective_emoji_affinity,
    filter_tool_schemas,
    is_tool_allowed,
)
from agent.prompts.router import ModeRouter


def _fake_schemas() -> list[dict]:
    names = sorted(MODE_TOOL_ALLOWLIST["concierge"] | MODE_TOOL_ALLOWLIST["support"])
    return [
        {"type": "function", "function": {"name": n, "description": n, "parameters": {"type": "object", "properties": {}}}}
        for n in names
        if n not in ("react_with_emoji", "switch_mode")
    ]


class _ScriptedLLM:
    def __init__(self, responses: list[dict]):
        self.responses = list(responses)
        self.calls: list[tuple[list[dict], list[dict] | None]] = []

    def chat(self, messages, tools=None):
        self.calls.append((messages, tools))
        if not self.responses:
            return {"role": "assistant", "content": "All set."}
        return self.responses.pop(0)


def _tool_call_msg(name: str, args: dict, call_id: str = "c1") -> dict:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ],
    }


def test_prompts_exist_and_are_separated():
    c = load_system_prompt("concierge", use_cache=False)
    s = load_system_prompt("support", use_cache=False)
    h = load_humanizer_prompt(use_cache=False)
    assert "GoodFoods Hearth" in c and "Step 1 — Reaction Gate" in c
    assert "GoodFoods Hearth" in s and "Step 1 — Reaction Gate (DISABLED)" in s
    assert "Rule Precedence" in c and "Rule Precedence" in s
    assert "{channel}" in h and "{max_emojis}" in h
    # Both prompts document the relay_staff_note boundary explicitly.
    assert "relay_staff_note" in c and "harmless hospitality" in c.lower()
    assert "relay_staff_note" in s and "kitchen" in s.lower()


def test_mode_allowlists_and_shared_boundary():
    assert is_tool_allowed("concierge", "react_with_emoji")
    assert not is_tool_allowed("support", "react_with_emoji")
    assert is_tool_allowed("concierge", "generate_review_link")
    assert not is_tool_allowed("support", "generate_review_link")
    assert is_tool_allowed("support", "create_support_ticket")
    assert not is_tool_allowed("concierge", "create_support_ticket")
    assert is_tool_allowed("support", "escalate_to_human")
    assert not is_tool_allowed("concierge", "escalate_to_human")
    # Confirmed decision A1: relay_staff_note is shared in both modes.
    assert is_tool_allowed("concierge", "relay_staff_note")
    assert is_tool_allowed("support", "relay_staff_note")
    # switch_mode is shared in both modes.
    assert is_tool_allowed("concierge", "switch_mode")
    assert is_tool_allowed("support", "switch_mode")

    all_s = [*_fake_schemas(), *CONTROL_TOOL_SCHEMAS]
    c_names = {s["function"]["name"] for s in filter_tool_schemas(all_s, "concierge")}
    s_names = {s["function"]["name"] for s in filter_tool_schemas(all_s, "support")}
    assert "react_with_emoji" in c_names and "react_with_emoji" not in s_names
    assert "create_support_ticket" in s_names and "create_support_ticket" not in c_names
    assert "relay_staff_note" in c_names and "relay_staff_note" in s_names
    assert len(RequestCategory) == 18


def test_router_questions_and_routing_rules():
    captured_payloads: list[dict] = []

    def make_router(answers: dict) -> ModeRouter:
        def transport(url, payload, headers, timeout):
            assert url.endswith("/v1beta/decisions")
            assert headers.get("x-goog-api-key") == "test-key"
            assert payload["model"] == "gemini-decision-2"
            captured_payloads.append(payload)
            return {"answers": answers, "usage": {"total_output_tokens": 0}}

        return ModeRouter(api_key="test-key", transport=transport)

    # 1. No reaction question (Confirmed decision A2).
    r_conc = make_router(
        {
            "mode": {"type": "choice", "choice": "concierge", "probabilities": {"concierge": 0.94, "support": 0.06}, "confidence": 0.94},
            "is_grievance_or_ops": {"type": "noul", "noul": 0.04, "confidence": 0.96},
            "is_allergy_or_safety": {"type": "noul", "noul": 0.02, "confidence": 0.98},
        }
    )
    d = r_conc.route("Book Church Street 8pm for 4", previous_mode="support", has_open_ticket=True)
    assert d.mode == "concierge" and d.source == "decisions_api"
    assert set(captured_payloads[-1]["questions"].keys()) == {"mode", "is_grievance_or_ops", "is_allergy_or_safety"}
    assert "previous_mode: support" in captured_payloads[-1]["input"]
    assert "has_open_ticket: true" in captured_payloads[-1]["input"]

    # 2. Mixed turn: grievance noul overrides concierge choice (Confirmed decision A3).
    r_mixed = make_router(
        {
            "mode": {"type": "choice", "choice": "concierge", "probabilities": {"concierge": 0.55, "support": 0.45}, "confidence": 0.55},
            "is_grievance_or_ops": {"type": "noul", "noul": 0.72, "confidence": 0.72},
            "is_allergy_or_safety": {"type": "noul", "noul": 0.05, "confidence": 0.95},
        }
    )
    d_mixed = r_mixed.route("Love your pizza but yesterday's was cold; also book Friday 8pm")
    assert d_mixed.mode == "support" and not d_mixed.allergy_or_safety

    # 3. Allergy/safety uses lower threshold (0.45) and sets safety flag.
    r_safe = make_router(
        {
            "mode": {"type": "choice", "choice": "concierge", "probabilities": {"concierge": 0.60, "support": 0.40}, "confidence": 0.60},
            "is_grievance_or_ops": {"type": "noul", "noul": 0.10, "confidence": 0.90},
            "is_allergy_or_safety": {"type": "noul", "noul": 0.51, "confidence": 0.51},
        }
    )
    d_safe = r_safe.route("My friend has a severe nut allergy, is The Anna safe?")
    assert d_safe.mode == "support" and d_safe.allergy_or_safety

    # 4. Offline / error fallback always returns concierge.
    def failing_transport(url, payload, headers, timeout):
        raise TimeoutError("boom")

    r_fail = ModeRouter(api_key="test-key", transport=failing_transport)
    d_fail = r_fail.route("Hello")
    assert d_fail.mode == "concierge" and d_fail.source == "fallback_default"

    # 5. Missing API key defaults to concierge cleanly.
    r_nokey = ModeRouter(api_key="")
    d_nokey = r_nokey.route("Hi")
    assert d_nokey.mode == "concierge" and d_nokey.source == "fallback_default"

    # 6. Proactive triggers default to concierge without calling API.
    d_pro = r_fail.route("", trigger=TriggerType.PRE_ARRIVAL_REMINDER)
    assert d_pro.mode == "concierge" and d_pro.source == "proactive_default"


def test_context_layering_prefix_cache_and_compaction():
    pc = PeerCardContext(name="Aarav", emoji_affinity=0.7, preferred_areas=["Indiranagar"])
    ss = SessionStateContext(active_reservations=[{"booking_code": "BK-1234", "slot": "20:00"}])
    env = TurnEnvelope(channel="imessage", now_ist=datetime(2026, 12, 19, 16, 0, tzinfo=IST))

    m1 = build_messages(mode="concierge", history=[{"role": "user", "content": "hi"}], peer_card=pc, session_state=ss, envelope=env)
    m2 = build_messages(mode="concierge", history=[{"role": "user", "content": "book 8pm"}], peer_card=pc, session_state=ss, envelope=env)
    # L1 static prefix must be byte-identical for prompt caching.
    assert m1[0] == m2[0]
    assert "emoji_affinity: 0.70" in m1[1]["content"]

    # Support forces emoji_affinity to 0.0.
    ms = build_messages(
        mode="support",
        history=[{"role": "user", "content": "cold pizza"}],
        peer_card=pc,
        envelope=env,
        handoff=HandoffEnvelope("concierge", "support", "complaint", ["discover_venue"], ["feedback_negative_grievance"]),
    )
    assert "emoji_affinity: 0.00" in ms[1]["content"]
    assert "Mid-Turn Mode Handoff Envelope" in ms[1]["content"]
    assert effective_emoji_affinity("concierge", 0.8, allergy_or_safety=True) == 0.0

    # Bulky old tool output gets compacted while recent turn keeps full JSON.
    big_venues = {"venues": [{"id": f"V{i}", "name": f"Outlet {i}", "desc": "x" * 100} for i in range(6)], "total_matched": 6}
    hist = [
        {"role": "user", "content": "turn 1"},
        {"role": "tool", "name": "search_restaurants", "tool_call_id": "t1", "content": json.dumps(big_venues)},
        {"role": "assistant", "content": "Here you go"},
        {"role": "user", "content": "turn 2"},
        {"role": "user", "content": "turn 3"},
        {"role": "tool", "name": "check_availability", "tool_call_id": "t2", "content": json.dumps({"available": True, "detail": "y" * 260})},
    ]
    comp = compact_history(hist)
    old_tool = next(m for m in comp if m.get("tool_call_id") == "t1")
    new_tool = next(m for m in comp if m.get("tool_call_id") == "t2")
    assert len(old_tool["content"]) < 200 and "venues_count" in old_tool["content"]
    assert "y" * 100 in new_tool["content"]


def test_humanizer_sanitize_rewrite_and_fact_guard():
    # Support strips emojis and review links deterministically.
    out_s = humanize_reply(
        "I sincerely apologize for the inconvenience! 😊 Really sorry about TK-9988 — manager will call in 30 min. https://search.google.com/local/writereview?placeid=123",
        mode="support",
        channel="imessage",
        emoji_affinity=0.9,
    )
    assert "😊" not in out_s.text
    assert "writereview" not in out_s.text
    assert "TK-9988" in out_s.text
    assert "support_review_link_blocked" in out_s.violations_found

    # Fact-preservation rolls back if rewrite drops BK code.
    bad_rewriter = _ScriptedLLM([{"role": "assistant", "content": "All locked in for 8pm, see you soon!"}])
    out_fb = humanize_reply(
        "Certainly! Your booking BK-4F92A1 is confirmed for 20:00 at ₹1,650.",
        mode="concierge",
        channel="web",
        emoji_affinity=0.5,
        llm_client=bad_rewriter,
    )
    assert out_fb.fallback_used and not out_fb.rewritten
    assert "BK-4F92A1" in out_fb.dropped_facts
    assert "BK-4F92A1" in out_fb.text and "₹1,650" in out_fb.text

    # Good rewrite preserves all facts verbatim.
    good_rewriter = _ScriptedLLM(
        [{"role": "assistant", "content": "Locked in at 20:00 (BK-4F92A1, ₹1,650). See you there!"}]
    )
    out_ok = humanize_reply(
        "Certainly! Your booking BK-4F92A1 is confirmed for 20:00 at ₹1,650.",
        mode="concierge",
        channel="web",
        emoji_affinity=0.5,
        llm_client=good_rewriter,
    )
    assert out_ok.rewritten and not out_ok.fallback_used
    assert "Certainly" not in out_ok.text

    ok, missing = verify_fact_preservation(
        "I cannot confirm nut-free safety for BK-1122.",
        "Looks totally fine for BK-1122!",
    )
    assert not ok and "dietary_safety_caution" in missing

    # Bubble splitter respects max_bubbles=3.
    long_text = " ".join([f"Sentence {i} is here with enough text." for i in range(25)])
    assert 1 <= len(split_into_bubbles(long_text)) <= 3

    # Echoed leading IST timestamp prefixes from history are stripped without touching body times.
    out_ts = humanize_reply(
        "[2026-12-19 16:55 IST] [2026-12-19 16:55 IST] Table is held for 19:00 at HSR.",
        mode="concierge",
        channel="web",
        emoji_affinity=0.3,
    )
    assert not out_ts.text.startswith("[2026-12-19")
    assert "19:00" in out_ts.text
    assert "echoed_timestamp_prefix" in out_ts.violations_found


def test_orchestrator_switch_mode_and_guards():
    executed: list[tuple[str, dict]] = []
    reactions: list[tuple[str, str, str]] = []

    def executor(name, args):
        executed.append((name, args))
        if name == "create_support_ticket":
            return {"ticket_code": "TK-5501", "sla_minutes": 30}
        if name == "check_availability":
            return {"available": True, "venue": "Indiranagar", "slot": "20:00"}
        return {"ok": True}

    # Starts in concierge (offline default), tries blocked tool, switches to support,
    # creates ticket, tries second switch (blocked by max_mode_switches=1), replies cleanly.
    llm = _ScriptedLLM(
        [
            _tool_call_msg("create_support_ticket", {"summary": "cold pizza"}, "c1"),
            _tool_call_msg(
                "switch_mode",
                {
                    "target_mode": "support",
                    "reason": "complaint",
                    "completed_categories": [],
                    "pending_categories": ["feedback_negative_grievance"],
                },
                "c2",
            ),
            _tool_call_msg("react_with_emoji", {"reaction_key": "love", "reason": "bad"}, "c3"),
            _tool_call_msg("create_support_ticket", {"summary": "cold pizza"}, "c4"),
            _tool_call_msg("switch_mode", {"target_mode": "concierge", "reason": "loop"}, "c5"),
            {"role": "assistant", "content": "Really sorry about that cold pizza — I've logged TK-5501 and our manager will call within 30 min."},
        ]
    )

    orch = PolicyOrchestrator(
        llm_client=llm,
        router=ModeRouter(api_key=""),  # defaults to concierge
        tool_schemas=_fake_schemas(),
        tool_executor=executor,
        reaction_sink=lambda k, e, r: reactions.append((k, e, r)),
    )
    res = orch.run_turn(
        "My pizza arrived cold yesterday",
        peer_card=PeerCardContext(name="Aarav", emoji_affinity=0.8),
    )

    assert res.final_mode == "support"
    assert len(res.mode_switches) == 1
    assert reactions == []
    assert executed == [("create_support_ticket", {"summary": "cold pizza"})]
    reasons = [ev.detail.get("reason") for ev in res.policy_events if ev.kind == "policy_block"]
    assert "not_in_allowlist" in reasons  # both create_support_ticket in concierge & react_with_emoji in support
    assert "switch_cap" in reasons
    assert "TK-5501" in res.output.text
    # Verify tool lists exposed to the LLM changed after switch_mode.
    first_tools = {t["function"]["name"] for t in llm.calls[0][1]}
    after_switch_tools = {t["function"]["name"] for t in llm.calls[2][1]}
    assert "react_with_emoji" in first_tools and "create_support_ticket" not in first_tools
    assert "create_support_ticket" in after_switch_tools and "react_with_emoji" not in after_switch_tools


def test_orchestrator_step1_reaction_order_guard():
    reactions: list[tuple[str, str, str]] = []
    llm = _ScriptedLLM(
        [
            _tool_call_msg("react_with_emoji", {"reaction_key": "love", "reason": "rave praise"}, "r1"),
            _tool_call_msg("recall_memory", {"query": "usual"}, "m1"),
            _tool_call_msg("react_with_emoji", {"reaction_key": "ack", "reason": "late"}, "r2"),
            {"role": "assistant", "content": "Glad you loved it! Same quiet corner tonight?"},
        ]
    )
    orch = PolicyOrchestrator(
        llm_client=llm,
        router=ModeRouter(api_key=""),
        tool_schemas=_fake_schemas(),
        tool_executor=lambda n, a: {"memories": []},
        reaction_sink=lambda k, e, r: reactions.append((k, e, r)),
    )
    res = orch.run_turn("Tiramisu was unreal!!", peer_card=PeerCardContext(name="Aarav", emoji_affinity=0.7))
    assert len(reactions) == 1 and reactions[0][0] == "love"
    assert res.reaction and res.reaction["emoji"] == "❤️"
    assert any(
        ev.kind == "policy_block" and ev.detail.get("reason") == "reaction_cap"
        for ev in res.policy_events
    )


def test_orchestrator_allows_reaction_after_domain_tool():
    """Step ordering is prompt-driven; only max_reactions_per_turn and safety gates apply."""
    reactions: list[tuple[str, str, str]] = []
    llm = _ScriptedLLM(
        [
            _tool_call_msg("check_availability", {"venue_id": "V1"}, "a1"),
            _tool_call_msg("react_with_emoji", {"reaction_key": "ack", "reason": "after lookup"}, "r1"),
            {"role": "assistant", "content": "Indiranagar is free at 8pm."},
        ]
    )
    orch = PolicyOrchestrator(
        llm_client=llm,
        router=ModeRouter(api_key=""),
        tool_schemas=_fake_schemas(),
        tool_executor=lambda n, a: {"available": True},
        reaction_sink=lambda k, e, r: reactions.append((k, e, r)),
    )
    res = orch.run_turn("Check 8pm", peer_card=PeerCardContext(name="Aarav", emoji_affinity=0.7))
    assert len(reactions) == 1 and reactions[0][0] == "ack"
    assert res.reaction and res.reaction["emoji"] == "👍"
    assert not any(
        ev.kind == "policy_block" and ev.detail.get("reason") == "after_step_1"
        for ev in res.policy_events
    )


def test_orchestrator_breaks_repeated_blocked_call_loop_with_synthesis():
    """Repeated identical failing/blocked tool calls trigger tools-free synthesis instead of hitting step cap."""
    reactions: list[tuple[str, str, str]] = []
    menu_card = {"type": "dish_carousel", "heading": "Menu", "items": [{"id": "PIZ-001", "name": "Margherita"}]}
    llm = _ScriptedLLM(
        [
            _tool_call_msg("search_menu_items", {"query": "best sellers"}, "m1"),
            _tool_call_msg("react_with_emoji", {"reaction_key": "ack", "reason": "first"}, "r1"),
            _tool_call_msg("react_with_emoji", {"reaction_key": "ack", "reason": "same"}, "r2"),
            _tool_call_msg("react_with_emoji", {"reaction_key": "ack", "reason": "same"}, "r3"),
            {"role": "assistant", "content": "Go for the Margherita — it's our classic wood-fired favorite."},
        ]
    )
    orch = PolicyOrchestrator(
        llm_client=llm,
        router=ModeRouter(api_key=""),
        tool_schemas=_fake_schemas(),
        tool_executor=lambda n, a: {"ok": True, "data": {"items": [{"name": "Margherita"}]}, "card_hint": menu_card},
        reaction_sink=lambda k, e, r: reactions.append((k, e, r)),
    )
    res = orch.run_turn("What do you recommend?", peer_card=PeerCardContext(name="Aarav", emoji_affinity=0.7))
    assert not res.hit_step_cap
    assert len(reactions) == 1
    assert "Margherita" in res.output.text
    assert res.card_hints == [menu_card]
    # Synthesis call must have been invoked with tools=None.
    assert llm.calls[-1][1] is None
    # Loop stopped well before max_steps (10).
    assert len(llm.calls) == 5


def test_orchestrator_strips_card_hint_from_tool_messages_sent_to_llm():
    menu_card = {
        "type": "dish_carousel",
        "heading": "Dietary-checked picks",
        "items": [{"id": "VGN-006", "name": "Vegan Margherita"}],
    }
    llm = _ScriptedLLM(
        [
            _tool_call_msg("search_menu_items", {"query": "vegan"}, "m1"),
            {"role": "assistant", "content": "I pulled a few vegan options for you."},
        ]
    )
    orch = PolicyOrchestrator(
        llm_client=llm,
        router=ModeRouter(api_key=""),
        tool_schemas=_fake_schemas(),
        tool_executor=lambda n, a: {
            "ok": True,
            "data": {"items": [{"name": "Vegan Margherita"}]},
            "thought_note": "Found 1 vegan dish.",
            "card_hint": menu_card,
        },
    )
    res = orch.run_turn("Any vegan picks?")
    assert res.card_hints == [menu_card]
    tool_msgs = [m for m in res.turn_messages if m.get("role") == "tool"]
    assert len(tool_msgs) == 1
    parsed = json.loads(tool_msgs[0]["content"])
    assert "card_hint" not in parsed
    assert parsed["data"]["items"][0]["name"] == "Vegan Margherita"


def test_humanizer_strips_bare_json_card_and_mid_reply_timestamp():
    raw = (
        "Since you're near Marathahalli, I've pulled some dairy-free options.\n\n"
        "Just a heads-up: these share a wood-fired oven with dairy, so confirm with your server.\n\n"
        "[2026-12-19 17:53 IST]\n"
        '{\n  "type": "dish_carousel",\n  "heading": "Dairy-Free Picks",\n'
        '  "items": [{"id": "VGN-009", "name": "Vegan Anna Pizza"}]\n}'
    )
    out = humanize_reply(raw, mode="concierge", channel="web")
    assert "dish_carousel" not in out.text
    assert "2026-12-19 17:53 IST" not in out.text
    assert "{" not in out.text
    assert "echoed_timestamp_prefix" in out.violations_found
    assert "leaked_json_object" in out.violations_found
    assert len(out.bubbles) == 2
    assert "Marathahalli" in out.bubbles[0]
    assert "wood-fired oven" in out.bubbles[1]


def test_humanizer_strips_inline_bracketed_timestamps():
    raw = (
        "Since you're looking for something to sip on with your pizza, here are a few ideas: "
        "🍹[2026-12-20 08:44 IST] 1. For something refreshing: Our Yuzu or Peach Kombucha are super chilled and craft-made. "
        "🍑[2026-12-20 08:44 IST] 2.\n\n"
        "For a bit of a kick: Try the Iced Tea—it's made with Cold Brew Darjeeling and a hint of rosemary. "
        "🌿[2026-12-20 08:44 IST] 3. Classic vibes: You can't go wrong with a cold Ginger Ale or just some standard soft drinks.\n\n"
        "[2026-12-20 08:44 IST] We'll also have our wine and beer list ready for you when you arrive!"
    )
    out = humanize_reply(raw, mode="concierge", channel="web", emoji_affinity=0.5)
    assert "2026-12-20" not in out.text
    assert "IST]" not in out.text
    assert "echoed_timestamp_prefix" in out.violations_found
    assert "🍹 1." in out.text
    assert "🍑 2." in out.text
    assert "🌿 3." in out.text
    assert "We'll also have our wine and beer list ready for you when you arrive!" in out.text

    # No-space sandwich inserts a single space instead of gluing words together.
    out_sandwich = humanize_reply(
        "hello[2026-12-20 08:44 IST]world",
        mode="concierge",
        channel="web",
    )
    assert out_sandwich.text == "hello world"

    # Space before punctuation left by removal is cleaned up.
    out_punct = humanize_reply(
        "done [2026-12-20 08:44 IST].",
        mode="concierge",
        channel="web",
    )
    assert out_punct.text == "done."

    # Alternate valid bracketed timestamp formats are removed while non-timestamp text stays.
    out_variants = humanize_reply(
        "See you 2026-12-20 at 19:00 [optional note] [2026-12-20 08:44:12 IST] [2026-12-20T08:44+05:30] [2026-12-20 08:44]!",
        mode="concierge",
        channel="web",
    )
    assert out_variants.text == "See you 2026-12-20 at 19:00 [optional note]!"
    assert "echoed_timestamp_prefix" in out_variants.violations_found


def test_freeform_emoji_schema_orchestrator_and_limits():
    react_schema = next(
        s for s in CONTROL_TOOL_SCHEMAS if s["function"]["name"] == "react_with_emoji"
    )
    params = react_schema["function"]["parameters"]
    assert "emoji" in params["properties"]
    assert "enum" not in params["properties"]["emoji"]
    assert params["required"] == ["emoji", "reason"]

    for chosen in ("🍕", "🎉", "😋", "⭐", "‼️", "❤️‍🔥"):
        seen_rxns: list[tuple[str, str, str]] = []
        llm = _ScriptedLLM(
            [
                _tool_call_msg("react_with_emoji", {"emoji": chosen, "reason": "fits the vibe"}, "r1"),
                {"role": "assistant", "content": "Got you!"},
            ]
        )
        orch = PolicyOrchestrator(
            llm_client=llm,
            router=ModeRouter(api_key=""),
            tool_schemas=_fake_schemas(),
            tool_executor=lambda n, a: {"ok": True},
            reaction_sink=lambda k, e, r: seen_rxns.append((k, e, r)),
        )
        res = orch.run_turn("Craving pizza tonight!", peer_card=PeerCardContext(name="Aarav", emoji_affinity=0.35))
        assert len(seen_rxns) == 1 and seen_rxns[0][1] == chosen
        assert res.reaction and res.reaction["emoji"] == chosen

    # Non-emoji prose and empty strings are rejected.
    for bad in ("hello", ""):
        seen_rxns = []
        llm = _ScriptedLLM(
            [
                _tool_call_msg("react_with_emoji", {"emoji": bad, "reason": "bad input"}, "r1"),
                {"role": "assistant", "content": "Got you!"},
            ]
        )
        orch = PolicyOrchestrator(
            llm_client=llm,
            router=ModeRouter(api_key=""),
            tool_schemas=_fake_schemas(),
            tool_executor=lambda n, a: {"ok": True},
            reaction_sink=lambda k, e, r: seen_rxns.append((k, e, r)),
        )
        res = orch.run_turn("Hi", peer_card=PeerCardContext(name="Aarav", emoji_affinity=0.35))
        assert seen_rxns == []
        assert res.reaction is None
        assert res.tool_trace[0]["result"]["reacted"] is False

    # Default emoji_affinity=0.35 allows up to 3 inline emojis in concierge mode.
    out_default = humanize_reply(
        "Sounds awesome 🍕 Let's lock in 20:00 🗓️ Can't wait 🎉 ✨",
        mode="concierge",
        channel="web",
        emoji_affinity=0.35,
    )
    assert "🍕" in out_default.text and "🗓️" in out_default.text and "🎉" in out_default.text
    assert "✨" not in out_default.text
    assert "emoji_policy_trimmed" in out_default.violations_found

    # Low affinity (0.10), support mode, and allergy/safety still enforce 0 emojis.
    for kw in (
        {"mode": "concierge", "emoji_affinity": 0.10},
        {"mode": "support", "emoji_affinity": 0.80},
        {"mode": "concierge", "emoji_affinity": 0.80, "allergy_or_safety": True},
    ):
        out_zero = humanize_reply("Hello 🍕🎉❤️", channel="web", **kw)
        assert "🍕" not in out_zero.text and "🎉" not in out_zero.text and "❤️" not in out_zero.text


def test_guest_name_in_dynamic_system_context_all_modes():
    static_c = load_system_prompt("concierge")
    static_s = load_system_prompt("support")
    peer = PeerCardContext(name="Ananya Rao")

    msgs_c = build_messages(mode="concierge", history=[], peer_card=peer)
    assert msgs_c[0]["role"] == "system" and msgs_c[0]["content"] == static_c
    assert msgs_c[1]["role"] == "system"
    assert "- guest_name: Ananya Rao" in msgs_c[1]["content"]
    assert "Ananya Rao" not in msgs_c[0]["content"]

    msgs_s = build_messages(mode="support", history=[], peer_card=peer)
    assert msgs_s[0]["role"] == "system" and msgs_s[0]["content"] == static_s
    assert msgs_s[1]["role"] == "system"
    assert "- guest_name: Ananya Rao" in msgs_s[1]["content"]
    assert "Ananya Rao" not in msgs_s[0]["content"]


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
