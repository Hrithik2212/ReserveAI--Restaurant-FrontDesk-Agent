"""6. Full V1 MCP Tool Registry Contract & Smoke Tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from db import get_conn
from tools import TOOL_HANDLERS, TOOL_SCHEMAS, dispatch_tool

IST = timezone(timedelta(hours=5, minutes=30))


def test_catering_tool_excluded_from_v1():
    names = {s["function"]["name"] for s in TOOL_SCHEMAS}
    assert "create_catering_inquiry" not in names
    assert "react_to_message" in names
    assert "dietary_guardrail_check" in names
    assert len(names) == len(TOOL_HANDLERS) == 22


def test_unknown_tool_and_bad_args_rejected_cleanly():
    u = dispatch_tool("nonexistent_tool", {})
    assert u["ok"] is False and "Unknown" in u["error"]
    b = dispatch_tool("search_restaurants", {"limit": 999})
    assert b["ok"] is False and "Invalid arguments" in b["error"]


def test_discovery_tools_via_dispatcher():
    r = dispatch_tool("search_restaurants", {"city": "Hyderabad", "limit": 5})
    assert r["ok"] and r["data"]["total_matched"] == 19

    d = dispatch_tool("get_restaurant_details", {"venue_id_or_slug": "indiranagar"})
    assert d["ok"] and d["data"]["slug"] == "indiranagar" and len(d["data"]["table_summary"]) > 0

    o = dispatch_tool("get_offers_and_programs", {"venue_id_or_slug": "whitefield", "promo_type": "offer"})
    assert o["ok"] and any(p["promo_code"] == "OFF-UNLIMITED" and p["eligible_for_requested_venue"] for p in o["data"]["promotions"])


def test_memory_save_and_recall_via_dispatcher():
    s = dispatch_tool("save_memory", {
        "user_id": "+919845011111",
        "subject": "self",
        "category": "test_note",
        "content": "Smoke test preference: window seat at sunset.",
    })
    assert s["ok"] and s["data"]["saved"] is True
    mem_id = s["data"]["memory"]["id"]
    try:
        rc = dispatch_tool("recall_memory", {"user_id": "+919845011111", "query": "window seat"})
        assert rc["ok"] and len(rc["data"]["memories"]) >= 1
    finally:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM memories WHERE id = %s", (mem_id,))


def test_memory_list_and_delete():
    from tools.memory import delete_memory, list_memories

    s = dispatch_tool("save_memory", {
        "user_id": "+919845011111",
        "subject": "self",
        "category": "test_note",
        "content": "Temporary memory to verify list and delete.",
    })
    assert s["ok"] and s["data"]["saved"] is True
    mem_id = s["data"]["memory"]["id"]

    try:
        listed = list_memories("+919845011111")
        assert listed["ok"] is True
        assert any(m["id"] == mem_id for m in listed["data"]["memories"])

        bad_uuid = delete_memory("+919845011111", "not-a-uuid")
        assert bad_uuid["ok"] is False

        wrong_owner = delete_memory("+919845066666", mem_id)
        assert wrong_owner["ok"] is False

        deleted = delete_memory("+919845011111", mem_id)
        assert deleted["ok"] is True and deleted["data"]["deleted"] is True

        after = list_memories("+919845011111")
        assert after["ok"] is True
        assert all(m["id"] != mem_id for m in after["data"]["memories"])
    finally:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM memories WHERE id = %s", (mem_id,))


def test_lifecycle_review_refusal_and_quiet_hours_shift():
    # Divya has negative feedback at Koramangala -> review link refused.
    ref = dispatch_tool("generate_review_link", {
        "venue_id_or_slug": "koramangala",
        "draft_snippet": "Should never generate",
        "user_id": "+919845066666",
    })
    assert ref["ok"] is False

    # Aarav has positive feedback at Church Street -> review link allowed.
    ok_rev = dispatch_tool("generate_review_link", {
        "venue_id_or_slug": "church-street",
        "draft_snippet": "Loved The Anna!",
        "user_id": "+919845011111",
    })
    assert ok_rev["ok"] and "writereview?placeid=CHURCH_STREET_GFH" in ok_rev["data"]["maps_url"]

    # Quiet hours: 23:30 IST promo nudge shifts to 09:35 IST next day.
    late = (datetime.now(IST) + timedelta(days=20)).replace(hour=23, minute=30, second=0, microsecond=0).isoformat()
    idem = f"test-quiet-{datetime.now(IST).timestamp()}"
    sc = dispatch_tool("schedule_followup", {
        "user_id": "+919845011111",
        "event_type": "ABANDONED_INTENT",
        "run_at_iso": late,
        "idempotency_key": idem,
    })
    assert sc["ok"] and sc["data"]["scheduled"] is True and sc["data"]["shifted_for_quiet_hours"] is True
    assert "T09:35:00" in sc["data"]["event"]["run_at"]

    # Duplicate idempotency key rejected cleanly.
    dup = dispatch_tool("schedule_followup", {
        "user_id": "+919845011111",
        "event_type": "ABANDONED_INTENT",
        "run_at_iso": late,
        "idempotency_key": idem,
    })
    assert dup["ok"] and dup["data"]["duplicate"] is True

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM scheduled_events WHERE idempotency_key = %s", (idem,))


def test_support_tools_via_dispatcher():
    chk = dispatch_tool("check_support_tickets", {"user_id": "+919845066666"})
    assert chk["ok"] and chk["data"]["open_count"] >= 1

    tk = dispatch_tool("create_support_ticket", {
        "user_id": "+919845011111",
        "venue_id_or_slug": "indiranagar",
        "category": "dietary_check",
        "severity": "medium",
        "summary": "Please confirm olive-oil-only brush on Garlic Bread.",
    })
    assert tk["ok"] and tk["card_hint"]["type"] == "support_ticket"
    tcode = tk["data"]["ticket"]["ticket_code"]

    esc = dispatch_tool("escalate_to_human", {"ticket_id_or_code": tcode, "brief_summary": "Guest needs live confirmation."})
    assert esc["ok"] and esc["data"]["escalated"] is True

    note = dispatch_tool("relay_staff_note", {"venue_id_or_slug": "indiranagar", "note_text": "Temp smoke test note"})
    assert note["ok"]
    nid = note["data"]["staff_note"]["id"]

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM support_tickets WHERE ticket_code = %s", (tcode,))
            cur.execute("DELETE FROM staff_notes WHERE id = %s", (nid,))
