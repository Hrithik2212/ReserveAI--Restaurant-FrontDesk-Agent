"""Tests for system-scheduled triggers, pre-fire guards, and personalized system-message firing."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from agent.scheduler import fire_scheduled_event, process_due_events
from db import get_conn
from tools.booking import confirm_booking, hold_table, modify_booking
from tools.common import IST


class RecordingLLM:
    """Fake LLM that captures every prompt message list and returns a fixed reply."""

    def __init__(self, reply: str = "See you soon at Indiranagar — we'll hold your table for 15 minutes."):
        self.provider_name = "mock"
        self.model = "recording-mock"
        self.reply = reply
        self.calls: list[list[dict[str, Any]]] = []

    def chat(self, messages: list[dict[str, Any]], tools: Any = None) -> dict[str, Any]:
        self.calls.append(messages)
        return {"role": "assistant", "content": self.reply}


def _future_date(days: int = 20) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _cleanup_date(bdate: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM support_tickets WHERE reservation_id IN (SELECT id FROM reservations WHERE booking_date = %s)",
                (bdate,),
            )
            cur.execute(
                "DELETE FROM attribution_events WHERE reservation_id IN (SELECT id FROM reservations WHERE booking_date = %s)",
                (bdate,),
            )
            cur.execute("DELETE FROM reservations WHERE booking_date = %s", (bdate,))


def _create_confirmed_booking(bdate: str, slot: str = "20:00", dietary_note: str | None = "dairy-free") -> tuple[str, str, list[dict[str, Any]]]:
    h = hold_table(
        "indiranagar",
        bdate,
        slot,
        4,
        "Aarav",
        user_id="+919845011111",
        dietary_note=dietary_note,
    )
    assert h["ok"] and h["data"]["held"] is True
    c = confirm_booking(h["data"]["booking_code"])
    assert c["ok"] and c["data"]["confirmed"] is True
    return c["data"]["booking_id"], c["data"]["booking_code"], c["data"]["scheduled_reminders"]


def test_schedules_three_events_with_demo_feedback_window():
    bdate = _future_date(21)
    _cleanup_date(bdate)
    try:
        bid, _code, jobs = _create_confirmed_booking(bdate, slot="20:00")
        by_type = {j["event_type"]: j for j in jobs}
        assert set(by_type.keys()) == {
            "PRE_ARRIVAL_REMINDER",
            "PRE_ARRIVAL_HEADSUP",
            "POST_VISIT_FEEDBACK",
        }

        slot_dt = datetime.fromisoformat(f"{bdate}T20:00:00").replace(tzinfo=IST)
        fb_run_at = datetime.fromisoformat(by_type["POST_VISIT_FEEDBACK"]["run_at"])
        delta_min = (fb_run_at - slot_dt).total_seconds() / 60.0
        # Demo spec: T + 3-4 hr ± 2 min => [178, 242] minutes after slot_time.
        assert 178 <= delta_min <= 242, f"Expected feedback offset in [178, 242], got {delta_min}"

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT event_type, payload FROM scheduled_events WHERE reservation_id = %s",
                    (bid,),
                )
                rows = cur.fetchall()
        assert len(rows) == 3
        for r in rows:
            assert r["payload"].get("slot_version") == 1
    finally:
        _cleanup_date(bdate)


def test_pre_fire_guard_cancels_when_booking_cancelled():
    bdate = _future_date(22)
    _cleanup_date(bdate)
    try:
        bid, _code, jobs = _create_confirmed_booking(bdate, slot="19:30")
        reminder_id = next(j["id"] for j in jobs if j["event_type"] == "PRE_ARRIVAL_REMINDER")

        # Simulate cancellation directly in DB while event is still PENDING.
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE reservations SET status = 'CANCELLED' WHERE id = %s", (bid,))
                cur.execute("UPDATE scheduled_events SET run_at = NOW() - INTERVAL '1 minute' WHERE id = %s", (reminder_id,))

        llm = RecordingLLM()
        res = fire_scheduled_event(reminder_id, force=True, llm_client=llm)
        assert res["action"] == "cancelled"
        assert res["status"] == "CANCELLED"
        assert res["reason"] == "reservation_cancelled"
        assert len(llm.calls) == 0
    finally:
        _cleanup_date(bdate)


def test_pre_fire_guard_cancels_stale_slot_version():
    bdate = _future_date(23)
    _cleanup_date(bdate)
    try:
        bid, code, jobs = _create_confirmed_booking(bdate, slot="19:00")
        reminder_id = next(j["id"] for j in jobs if j["event_type"] == "PRE_ARRIVAL_REMINDER")

        # Modify booking (increments slot_version to 2), then simulate stale v1 event staying PENDING.
        m = modify_booking(code, new_slot="20:00")
        assert m["ok"] and m["data"]["slot_version"] == 2
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE scheduled_events SET status = 'PENDING' WHERE id = %s", (reminder_id,))

        llm = RecordingLLM()
        res = fire_scheduled_event(reminder_id, force=True, llm_client=llm)
        assert res["action"] == "cancelled"
        assert res["status"] == "CANCELLED"
        assert res["reason"] == "stale_slot_version"
        assert len(llm.calls) == 0
    finally:
        _cleanup_date(bdate)


def test_feedback_skipped_when_open_support_ticket_exists():
    bdate = _future_date(24)
    _cleanup_date(bdate)
    try:
        bid, _code, jobs = _create_confirmed_booking(bdate, slot="13:00")
        fb_id = next(j["id"] for j in jobs if j["event_type"] == "POST_VISIT_FEEDBACK")

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT user_id, venue_id FROM reservations WHERE id = %s", (bid,))
                r = cur.fetchone()
                cur.execute(
                    """
                    INSERT INTO support_tickets (ticket_code, user_id, venue_id, reservation_id, category, severity, status, summary)
                    VALUES ('TKT-SCHED-TEST', %s, %s, %s, 'food_quality', 'high', 'OPEN', 'Lukewarm pizza')
                    """,
                    (r["user_id"], r["venue_id"], bid),
                )

        llm = RecordingLLM()
        res = fire_scheduled_event(fb_id, force=True, llm_client=llm)
        assert res["action"] == "skipped"
        assert res["status"] == "SKIPPED"
        assert res["reason"] == "open_support_ticket"
        assert len(llm.calls) == 0
    finally:
        _cleanup_date(bdate)


def test_fire_sends_system_message_persists_agent_bubble_and_attribution():
    bdate = _future_date(25)
    _cleanup_date(bdate)
    created_msg_ids: list[str] = []
    conv_id: str | None = None
    try:
        bid, code, jobs = _create_confirmed_booking(bdate, slot="20:00", dietary_note="lactose-free")
        rem_id = next(j["id"] for j in jobs if j["event_type"] == "PRE_ARRIVAL_REMINDER")

        # Make it due so process_due_events() picks it up via FOR UPDATE SKIP LOCKED.
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE scheduled_events SET run_at = NOW() - INTERVAL '1 minute' WHERE id = %s",
                    (rem_id,),
                )

        llm = RecordingLLM(f"Hey Aarav, your table at Indiranagar ({code}) is set for 8pm — we'll hold it till 8:15!")
        summary = process_due_events(limit=5, llm_client=llm)
        assert summary["claimed"] >= 1
        assert summary["sent"] >= 1

        matched = [r for r in summary["results"] if r["eventId"] == rem_id]
        assert len(matched) == 1
        result = matched[0]
        assert result["status"] == "SENT"
        assert result["action"] == "sent"
        conv_id = result["conversationId"]
        created_msg_ids = [b["id"] for b in result["agentTurn"]["bubbles"]]

        # Verify LLM received a role="system" trigger instruction (not role="user").
        assert len(llm.calls) == 1
        sent_messages = llm.calls[0]
        system_msgs = [m for m in sent_messages if m.get("role") == "system"]
        assert any("[SYSTEM TRIGGER: PRE_ARRIVAL_REMINDER]" in str(m.get("content")) for m in system_msgs)
        assert any("lactose-free" in str(m.get("content")) for m in system_msgs)
        assert not any("[SYSTEM TRIGGER:" in str(m.get("content")) for m in sent_messages if m.get("role") == "user")

        # Verify scheduled_events status & attribution_events row.
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT status FROM scheduled_events WHERE id = %s", (rem_id,))
                assert cur.fetchone()["status"] == "SENT"
                cur.execute(
                    """
                    SELECT stage, source_trigger FROM attribution_events
                    WHERE reservation_id = %s AND source_trigger = 'PRE_ARRIVAL_REMINDER'
                    """,
                    (bid,),
                )
                attr = cur.fetchone()
                assert attr is not None and attr["stage"] == "SENT"
    finally:
        if created_msg_ids:
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM messages WHERE id = ANY(%s::uuid[])", (created_msg_ids,))
        _cleanup_date(bdate)
