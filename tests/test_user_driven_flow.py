"""Integration tests for the wired USER_MESSAGE flow (DB + Orchestrator + Tools + FastAPI)."""

from __future__ import annotations

import json
import pathlib
import sys
import uuid

from fastapi.testclient import TestClient

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from agent.prompts.router import RouteDecision
from agent.service import (
    build_user_driven_tool_schemas,
    create_conversation,
    get_conversation_detail,
    handle_user_message,
    login_or_create_user,
)
from api.main import app
from db import ensure_message_columns, get_conn


class _StubRouter:
    def __init__(self, mode="concierge"):
        self.mode = mode

    def route(self, user_message, **kwargs):
        return RouteDecision(
            mode=self.mode,
            confidence=0.99,
            source="test_stub",
            reason="unit_test",
        )


class _ScriptedProviderLLM:
    def __init__(self, provider_name: str, model: str, responses: list[dict]):
        self.provider_name = provider_name
        self.model = model
        self.responses = list(responses)
        self.seen_messages: list[list[dict]] = []

    def chat(self, messages, tools=None):
        self.seen_messages.append(messages)
        if not self.responses:
            return {"role": "assistant", "content": "All set."}
        return self.responses.pop(0)


def _cleanup_user(user_id: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))


def test_user_driven_tool_schemas_filter_and_strip_user_id():
    schemas = build_user_driven_tool_schemas()
    names = {s["function"]["name"] for s in schemas}
    assert "react_to_message" not in names
    assert "schedule_followup" not in names
    assert "search_restaurants" in names
    assert "dietary_guardrail_check" in names
    for sc in schemas:
        props = sc["function"]["parameters"].get("properties") or {}
        req = sc["function"]["parameters"].get("required") or []
        assert "user_id" not in props, f"user_id leaked in {sc['function']['name']}"
        assert "user_id" not in req, f"user_id required in {sc['function']['name']}"


def test_end_to_end_turn_with_mid_chat_model_switch_and_db_timestamps():
    ensure_message_columns()
    phone = f"+9199{uuid.uuid4().int % 100000000:08d}"
    user = login_or_create_user(phone, name="Test Diner")
    uid = user["userId"]
    try:
        conv = create_conversation(uid)
        cid = conv["id"]

        # Turn 1: Gemini reacts warmly + searches restaurants with Gemini thought_signature and call_0.
        gemini_llm = _ScriptedProviderLLM(
            "gemini",
            "gemini-2.5-flash",
            [
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_0",
                            "type": "function",
                            "extra_content": {"google": {"thought_signature": "gem_sig_1"}},
                            "function": {
                                "name": "react_with_emoji",
                                "arguments": json.dumps({"reaction_key": "love", "reason": "warm greeting"}),
                            },
                        },
                        {
                            "id": "call_1",
                            "type": "function",
                            "extra_content": {"google": {"thought_signature": "gem_sig_2"}},
                            "function": {
                                "name": "search_restaurants",
                                "arguments": json.dumps({"area": "Indiranagar", "limit": 2}),
                            },
                        },
                    ],
                },
                {
                    "role": "assistant",
                    "content": "Indiranagar has great wood-fired spots open tonight. Want me to check 20:00?",
                },
            ],
        )

        r1 = handle_user_message(
            cid,
            "Hey! Love this place — any Indiranagar tables for 4 tonight?",
            llm_client=gemini_llm,
            router=_StubRouter("concierge"),
        )
        assert r1["modelUsed"] == {"provider": "gemini", "model": "gemini-2.5-flash"}
        assert r1["userMessage"]["bubbles"][0]["createdAt"].endswith("+05:30")
        assert r1["agentTurn"]["bubbles"][0]["createdAt"].endswith("+05:30")
        assert r1["userMessage"]["bubbles"][0].get("tapback") == "❤️"
        assert r1["agentTurn"]["thought"]["steps"]

        # Turn 2: Switch mid-conversation to OpenRouter Llama with colliding call_0!
        openrouter_llm = _ScriptedProviderLLM(
            "openrouter",
            "meta-llama/llama-3.1-8b-instruct",
            [
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_0",  # collides with turn 1!
                            "type": "function",
                            "function": {
                                "name": "recall_memory",
                                "arguments": json.dumps({"query": "preferences"}),
                            },
                        }
                    ],
                },
                {
                    "role": "assistant",
                    "content": "Checked your profile — ready to hold Indiranagar at 20:00 for 4!",
                },
            ],
        )

        r2 = handle_user_message(
            cid,
            "Remember my usual preferences?",
            llm_client=openrouter_llm,
            router=_StubRouter("concierge"),
        )
        assert r2["modelUsed"] == {"provider": "openrouter", "model": "meta-llama/llama-3.1-8b-instruct"}
        # Verify prior user/assistant messages arrived with IST timestamp prefixes.
        sent_to_or = openrouter_llm.seen_messages[0]
        assert any(
            m["role"] == "user" and m["content"].startswith("[") and " IST] Hey! Love this place" in m["content"]
            for m in sent_to_or
        )
        assert any(
            m["role"] == "assistant" and isinstance(m.get("content"), str) and " IST] Indiranagar has great" in m["content"]
            for m in sent_to_or
        )
        # Verify hydrated DB conversation preserves turns, timestamps, model metadata, and tapback.
        detail = get_conversation_detail(cid)
        assert detail is not None
        assert len(detail["turns"]) == 4  # u1, a1, u2, a2
        assert detail["turns"][0]["bubbles"][0]["tapback"] == "❤️"
        assert detail["turns"][1]["modelId"] == "gemini-2.5-flash"
        assert detail["turns"][3]["modelId"] == "meta-llama/llama-3.1-8b-instruct"
        assert all(
            b["createdAt"].endswith("+05:30")
            for t in detail["turns"]
            for b in t["bubbles"]
        )
    finally:
        _cleanup_user(uid)


def test_fastapi_endpoints():
    client = TestClient(app)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True
    assert health.json()["db"]["venues"] >= 60

    models = client.get("/api/models")
    assert models.status_code == 200
    assert "providers" in models.json()

    phone = f"+9198{uuid.uuid4().int % 100000000:08d}"
    login = client.post("/api/auth/login", json={"phone": phone, "name": "API Guest"})
    assert login.status_code == 200
    uid = login.json()["user"]["userId"]
    try:
        created = client.post("/api/conversations", json={"user_id": uid, "title": "API test"})
        assert created.status_code == 200
        cid = created.json()["conversation"]["id"]

        listed = client.get(f"/api/conversations?user_id={uid}")
        assert listed.status_code == 200
        assert any(c["id"] == cid for c in listed.json()["conversations"])

        detail = client.get(f"/api/conversations/{cid}")
        assert detail.status_code == 200
        assert detail.json()["conversation"]["id"] == cid
    finally:
        _cleanup_user(uid)


def test_fallback_llm_client_vaaya_to_gemini_to_openrouter():
    from agent.llm import FallbackLLMClient

    class _FailingLLM:
        available = True

        def __init__(self, provider_name: str, model: str, err: str):
            self.provider_name = provider_name
            self.model = model
            self.err = err

        def chat(self, messages, tools=None):
            raise RuntimeError(self.err)

    class _OkLLM:
        available = True

        def __init__(self, provider_name: str, model: str, reply: str):
            self.provider_name = provider_name
            self.model = model
            self.reply = reply

        def chat(self, messages, tools=None):
            return {"role": "assistant", "content": self.reply}

    # Primary (vaaya) fails -> gemini fails -> openrouter succeeds
    fb = FallbackLLMClient(
        [
            _FailingLLM("vaaya", "google/gemma-4-26b-a4b-it:free", "rate limited"),
            _FailingLLM("gemini", "gemini-2.5-flash", "timeout"),
            _OkLLM("openrouter", "meta-llama/llama-3.1-8b-instruct", "Fallback reply"),
        ]
    )
    out = fb.chat([{"role": "user", "content": "hi"}], None)
    assert out["content"] == "Fallback reply"
    assert fb.provider_name == "openrouter"
    assert fb.model == "meta-llama/llama-3.1-8b-instruct"
    assert [a["provider"] for a in fb.attempts] == ["vaaya", "gemini", "openrouter"]
    assert [a["ok"] for a in fb.attempts] == [False, False, True]


def test_freeform_emoji_flows_end_to_end_to_db_and_response():
    ensure_message_columns()
    phone = f"+9199{uuid.uuid4().int % 100000000:08d}"
    user = login_or_create_user(phone, name="Pizza Lover")
    uid = user["userId"]
    try:
        conv = create_conversation(uid)
        cid = conv["id"]

        llm = _ScriptedProviderLLM(
            "gemini",
            "gemini-2.5-flash",
            [
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_rxn",
                            "type": "function",
                            "function": {
                                "name": "react_with_emoji",
                                "arguments": json.dumps({"emoji": "🍕", "reason": "pizza craving"}),
                            },
                        }
                    ],
                },
                {
                    "role": "assistant",
                    "content": "You came to the right place 🍕 Want Indiranagar or Church Street tonight? 🔥",
                },
            ],
        )

        res = handle_user_message(
            cid,
            "Craving wood-fired pizza tonight!",
            llm_client=llm,
            router=_StubRouter("concierge"),
        )
        assert res["userMessage"]["bubbles"][0].get("tapback") == "🍕"
        assert "🍕" in res["agentTurn"]["bubbles"][0]["text"]
        assert "🔥" in res["agentTurn"]["bubbles"][0]["text"]

        detail = get_conversation_detail(cid)
        assert detail is not None
        assert detail["turns"][0]["bubbles"][0]["tapback"] == "🍕"
    finally:
        _cleanup_user(uid)


def test_first_time_login_requires_name_and_subsequent_login_keeps_name():
    ensure_message_columns()
    client = TestClient(app)
    phone = f"+9198{uuid.uuid4().int % 100000000:08d}"
    uid: str | None = None
    try:
        # Step 1: First-time phone with no name -> asks for name, does not insert row.
        r1 = client.post("/api/auth/login", json={"phone": phone})
        assert r1.status_code == 200
        body1 = r1.json()
        assert body1["needsName"] is True
        assert body1["isNewUser"] is True
        assert "user" not in body1

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM users WHERE phone_or_handle = %s", (phone,))
                assert cur.fetchone() is None

        # Step 2: First-time phone with name -> creates user with trimmed name.
        r2 = client.post("/api/auth/login", json={"phone": phone, "name": "  Ananya   Rao  "})
        assert r2.status_code == 200
        body2 = r2.json()
        assert body2["needsName"] is False
        assert body2["isNewUser"] is True
        assert body2["user"]["name"] == "Ananya Rao"
        uid = body2["user"]["userId"]

        # Step 3: Subsequent login (even without name or with a different name) -> unchanged.
        r3 = client.post("/api/auth/login", json={"phone": phone})
        assert r3.status_code == 200
        body3 = r3.json()
        assert body3["needsName"] is False
        assert body3["isNewUser"] is False
        assert body3["user"]["name"] == "Ananya Rao"

        r4 = client.post("/api/auth/login", json={"phone": phone, "name": "Someone Else"})
        assert r4.status_code == 200
        body4 = r4.json()
        assert body4["needsName"] is False
        assert body4["isNewUser"] is False
        assert body4["user"]["name"] == "Ananya Rao"
    finally:
        if uid:
            _cleanup_user(uid)
