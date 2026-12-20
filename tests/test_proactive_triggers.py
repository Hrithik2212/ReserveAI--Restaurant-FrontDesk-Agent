"""Tests for ABANDONED_INTENT and WINBACK_OFFER proactive triggers."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta
from typing import Any

from agent.proactive_triggers import (
    AbandonedIntentClassifier,
    extract_discussed_slot,
    scan_abandoned_threads,
    scan_winback_candidates,
)
from agent.scheduler import fire_scheduled_event
from db import get_conn
from tools.common import IST


class RecordingLLM:
    def __init__(self, reply: str = "Hey! Still keen on that table?"):
        self.provider_name = "mock"
        self.model = "recording-mock"
        self.reply = reply
        self.calls: list[list[dict[str, Any]]] = []

    def chat(self, messages: list[dict[str, Any]], tools: Any = None) -> dict[str, Any]:
        self.calls.append(messages)
        return {"role": "assistant", "content": self.reply}


def _mock_transport(stage: str, p_abandoned: float, p_nudge: float):
    captured: list[dict[str, Any]] = []

    def _fn(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
        captured.append({"url": url, "payload": payload, "headers": headers})
        return {
            "answers": {
                "thread_stage": {
                    "choice": stage,
                    "probabilities": {stage: 0.92},
                },
                "is_abandoned_discovery": {"noul": p_abandoned},
                "should_nudge": {"noul": p_nudge},
            }
        }

    return _fn, captured


def _create_temp_user(prefix: str, *, promo_opt_in: bool = True) -> str:
    tag = uuid.uuid4().hex[:8]
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (phone_or_handle, channel, name, promo_opt_in)
                VALUES (%s, 'web', %s, %s)
                RETURNING id::text AS id
                """,
                (f"+9199{tag[:8]}", f"Guest {prefix}", promo_opt_in),
            )
            uid = cur.fetchone()["id"]
            cur.execute("INSERT INTO peer_cards (user_id, home_city) VALUES (%s, 'Bengaluru')", (uid,))
    return uid


def _cleanup_user(uid: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM attribution_events WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM scheduled_events WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM offers WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM feedback WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM support_tickets WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM receipts WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM reservations WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM conversations WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM users WHERE id = %s", (uid,))


def test_abandoned_classifier_positive_and_fail_closed():
    transport, captured = _mock_transport("discovering", 0.89, 0.85)
    clf = AbandonedIntentClassifier(api_key="test-key", transport=transport)
    verdict = clf.classify("[2026-12-19 21:15 IST] Guest: Table for 2 in Indiranagar tomorrow 8pm?", idle_minutes=180)
    assert verdict.is_abandoned is True
    assert verdict.thread_stage == "discovering"
    assert verdict.source == "decisions_api"
    assert set(captured[0]["payload"]["questions"].keys()) == {
        "thread_stage",
        "is_abandoned_discovery",
        "should_nudge",
    }

    # Declined thread must NOT be classified as abandoned.
    t2, _ = _mock_transport("resolved_or_declined", 0.15, 0.10)
    v2 = AbandonedIntentClassifier(api_key="test-key", transport=t2).classify("Guest: Never mind, thanks!")
    assert v2.is_abandoned is False

    # Missing key fails closed.
    v3 = AbandonedIntentClassifier(api_key="").classify("Guest: Table for 2?")
    assert v3.is_abandoned is False
    assert v3.source == "fallback_default"

    # Transport error fails closed.
    def _boom(*_args):
        raise TimeoutError("timeout")

    v4 = AbandonedIntentClassifier(api_key="test-key", transport=_boom).classify("Guest: Table for 2?")
    assert v4.is_abandoned is False
    assert v4.source == "fallback_default"


def test_extract_discussed_slot_from_tool_context():
    msgs = [
        {
            "tool_context": [
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "tc1",
                            "function": {
                                "name": "check_availability",
                                "arguments": json.dumps(
                                    {
                                        "venue_id_or_slug": "indiranagar",
                                        "booking_date": "2026-12-25",
                                        "slot": "20:00",
                                        "party_size": 2,
                                    }
                                ),
                            },
                        }
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": "tc1",
                    "name": "check_availability",
                    "content": json.dumps({"ok": True, "data": {"available": True, "venue_name": "Indiranagar"}}),
                },
            ]
        }
    ]
    slot = extract_discussed_slot(msgs)
    assert slot == {
        "venue_slug": "indiranagar",
        "venue_name": "Indiranagar",
        "booking_date": "2026-12-25",
        "slot": "20:00",
        "party_size": 2,
    }


def test_abandoned_scan_quiet_hours_idempotency_and_fire():
    uid = _create_temp_user("Aband")
    future_date = (date.today() + timedelta(days=5)).isoformat()
    # 21:30 IST + 2..4h lands in quiet hours (23:30..01:30) -> must shift to 09:35 IST next day.
    msg_dt = datetime.now(IST).replace(hour=21, minute=30, second=0, microsecond=0) - timedelta(days=1)
    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO conversations (user_id, thread_key, title, mode, last_updated_at, created_at)
                    VALUES (%s, %s, 'Indiranagar inquiry', 'concierge', %s, %s)
                    RETURNING id::text AS id
                    """,
                    (uid, f"ab-{uuid.uuid4().hex[:8]}", msg_dt, msg_dt),
                )
                cid = cur.fetchone()["id"]
                tool_ctx = [
                    {
                        "role": "tool",
                        "name": "check_availability",
                        "content": json.dumps(
                            {
                                "ok": True,
                                "data": {
                                    "available": True,
                                    "venue_slug": "indiranagar",
                                    "venue_name": "GoodFood Hearth — Indiranagar",
                                    "booking_date": future_date,
                                    "slot": "20:00",
                                    "party_size": 2,
                                },
                            }
                        ),
                    }
                ]
                cur.execute(
                    """
                    INSERT INTO messages (conversation_id, sender, mode, text, tool_context, created_at)
                    VALUES (%s, 'user', 'concierge', 'Table for 2 Indiranagar 8pm?', %s::jsonb, %s)
                    """,
                    (cid, json.dumps(tool_ctx), msg_dt),
                )

        transport, _ = _mock_transport("discovering", 0.90, 0.87)
        clf = AbandonedIntentClassifier(api_key="test-key", transport=transport)

        s1 = scan_abandoned_threads(conversation_id=cid, min_idle_minutes=0, classifier=clf)
        assert s1["enqueued"] == 1
        ev = s1["results"][0]["event"]
        run_at = datetime.fromisoformat(ev["run_at"]).astimezone(IST)
        assert (run_at.hour, run_at.minute) == (9, 35)
        assert ev["payload"]["shifted_for_quiet_hours"] is True

        # Max 1 nudge per thread: second scan must not enqueue another event.
        s2 = scan_abandoned_threads(conversation_id=cid, min_idle_minutes=0, classifier=clf)
        assert s2["scanned"] == 0 and s2["enqueued"] == 0

        llm = RecordingLLM("That 8pm slot at Indiranagar is still open — want me to hold it?")
        fired = fire_scheduled_event(ev["id"], force=True, llm_client=llm)
        assert fired["status"] == "SENT"
        assert fired["conversationId"] == cid
        assert fired["reason"] == "slot_still_open"
        sys_msgs = [m for m in llm.calls[0] if m.get("role") == "system"]
        assert any("[SYSTEM TRIGGER: ABANDONED_INTENT]" in str(m.get("content")) for m in sys_msgs)
        assert any("slot_still_open=true" in str(m.get("content")) for m in sys_msgs)
    finally:
        _cleanup_user(uid)


def test_winback_scan_filters_negative_and_fire_issues_offer():
    uid_pos = _create_temp_user("WinPos")
    uid_neg = _create_temp_user("WinNeg")
    visit_dt = datetime.now(IST) - timedelta(days=25)
    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id::text AS id FROM venues WHERE slug = 'church-street'")
                vid = cur.fetchone()["id"]
                for uid, rating, sent in ((uid_pos, 5, "positive"), (uid_neg, 2, "negative")):
                    cur.execute(
                        """
                        INSERT INTO reservations (booking_code, user_id, venue_id, guest_name, booking_date, slot, party_size, status, created_at, updated_at)
                        VALUES (%s, %s, %s, 'Guest', %s, '13:00', 2, 'COMPLETED', %s, %s)
                        RETURNING id::text AS id
                        """,
                        (f"WB-{uuid.uuid4().hex[:6].upper()}", uid, vid, visit_dt.date(), visit_dt, visit_dt),
                    )
                    rid = cur.fetchone()["id"]
                    cur.execute(
                        """
                        INSERT INTO feedback (user_id, reservation_id, venue_id, rating, sentiment, comment, created_at)
                        VALUES (%s, %s, %s, %s, %s, 'Feedback text', %s)
                        """,
                        (uid, rid, vid, rating, sent, visit_dt + timedelta(hours=4)),
                    )

        s_neg = scan_winback_candidates(user_id=uid_neg, min_days=21, max_days=30, force_due=True)
        assert s_neg["enqueued"] == 0

        s_pos = scan_winback_candidates(user_id=uid_pos, min_days=21, max_days=30, force_due=True)
        assert s_pos["enqueued"] == 1
        ev_id = s_pos["results"][0]["event"]["id"]

        llm = RecordingLLM("Welcome back! Here's a complimentary Classic Tiramisu on us.")
        fired = fire_scheduled_event(ev_id, force=True, llm_client=llm)
        assert fired["status"] == "SENT"
        assert fired["reason"] == "eligible_winback"
        sys_msgs = [m for m in llm.calls[0] if m.get("role") == "system"]
        assert any("[SYSTEM TRIGGER: WINBACK_OFFER]" in str(m.get("content")) for m in sys_msgs)
        assert any("EMBER-" in str(m.get("content")) for m in sys_msgs)

        # Verify single-use offer row exists and offer_card was persisted in messages.card_payload.
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT code, redeemed_at, expires_at FROM offers WHERE user_id = %s", (uid_pos,))
                offer = cur.fetchone()
                assert offer is not None and offer["redeemed_at"] is None
                cur.execute(
                    "SELECT card_payload FROM messages WHERE conversation_id = %s AND sender = 'agent' ORDER BY created_at DESC LIMIT 1",
                    (fired["conversationId"],),
                )
                msg = cur.fetchone()
                assert msg["card_payload"]["type"] == "offer_card"
                assert msg["card_payload"]["code"] == offer["code"]
    finally:
        _cleanup_user(uid_pos)
        _cleanup_user(uid_neg)
