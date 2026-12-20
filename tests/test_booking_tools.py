"""3. Table-Level Booking, Concurrency Race Protection, Expiry & Reminder Cascade Tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from db import get_conn
from tools.booking import (
    cancel_booking,
    check_availability,
    confirm_booking,
    get_booking,
    hold_table,
    modify_booking,
)


def _future_date(days: int = 12) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _cleanup_date(bdate: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM reservations WHERE booking_date = %s", (bdate,))


def test_hold_confirm_idempotent_modify_cancel_lifecycle():
    bdate = _future_date(14)
    _cleanup_date(bdate)
    try:
        chk = check_availability("indiranagar", bdate, "19:30", 4, preferred_zone="indoor")
        assert chk["ok"] and chk["data"]["available"] is True
        assert len(chk["data"]["suggested_tables"]) >= 1

        h = hold_table("indiranagar", bdate, "19:30", 4, "Test Guest", user_id="+919845011111", dietary_note="1 dairy-free")
        assert h["ok"] and h["data"]["held"] is True
        code = h["data"]["booking_code"]
        bid = h["data"]["booking_id"]
        assert h["card_hint"]["type"] == "attachment_doc"

        c1 = confirm_booking(code)
        assert c1["ok"] and c1["data"]["confirmed"] is True
        assert c1["data"]["idempotent_replay"] is False
        assert len(c1["data"]["scheduled_reminders"]) == 3
        assert {j["event_type"] for j in c1["data"]["scheduled_reminders"]} == {
            "PRE_ARRIVAL_REMINDER",
            "PRE_ARRIVAL_HEADSUP",
            "POST_VISIT_FEEDBACK",
        }
        assert c1["card_hint"]["type"] == "booking_pass"

        # Idempotent replay must not duplicate reminders.
        c2 = confirm_booking(code)
        assert c2["ok"] and c2["data"]["idempotent_replay"] is True
        assert len(c2["data"]["scheduled_reminders"]) == 0

        # Modify increments slot_version, cancels old reminders, queues 3 new ones.
        m = modify_booking(code, new_slot="20:30", new_party_size=2)
        assert m["ok"] and m["data"]["modified"] is True
        assert m["data"]["slot_version"] == 2
        assert m["data"]["cancelled_reminders"] == 3
        assert len(m["data"]["rescheduled_reminders"]) == 3

        g = get_booking(bid)
        assert g["ok"] and g["data"]["status"] == "MODIFIED"
        assert g["data"]["slot"] == "20:30"

        x = cancel_booking(code, reason="plans changed")
        assert x["ok"] and x["data"]["cancelled"] is True
        assert x["data"]["cancelled_reminders"] == 3
    finally:
        _cleanup_date(bdate)


def test_hold_expiry_blocks_confirm():
    bdate = _future_date(15)
    _cleanup_date(bdate)
    try:
        h = hold_table("church-street", bdate, "13:00", 2, "Expiry Test", hold_ttl_seconds=1)
        assert h["ok"] and h["data"]["held"] is True
        bid = h["data"]["booking_id"]
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE reservations SET hold_expires_at = NOW() - INTERVAL '5 seconds' WHERE id = %s", (bid,))
        c = confirm_booking(bid)
        assert c["ok"] is False
        assert "expired" in c["error"].lower()
    finally:
        _cleanup_date(bdate)


def test_parallel_hold_race_never_double_books_single_table():
    """Fill Akshay Nagar (smallest outlet: 9 tables / 32 seats) until only 1 table fits 6+,
    then fire 5 parallel hold_table requests and assert EXACTLY 1 succeeds."""
    bdate = _future_date(16)
    _cleanup_date(bdate)
    try:
        # Check which single 6-top or combinable seats exist at akshay-nagar.
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT vt.id::text AS id, vt.table_code, vt.seats
                    FROM venue_tables vt
                    JOIN venues v ON v.id = vt.venue_id
                    WHERE v.slug = 'akshay-nagar'
                    ORDER BY vt.seats DESC, vt.table_code ASC
                    """
                )
                tables = cur.fetchall()
                cur.execute("SELECT id::text AS id FROM venues WHERE slug = 'akshay-nagar'")
                vid = cur.fetchone()["id"]
                cur.execute("SELECT id::text AS id FROM users LIMIT 1")
                uid = cur.fetchone()["id"]

        # Occupy all tables EXCEPT the single largest table via a dummy confirmed booking.
        keep_open = tables[0]
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO reservations (booking_code, user_id, venue_id, guest_name, booking_date, slot, party_size, status)
                    VALUES ('GFH-RACE-BLOCK', %s, %s, 'Blocker', %s, '21:00', 20, 'CONFIRMED')
                    RETURNING id
                    """,
                    (uid, vid, bdate),
                )
                rid = cur.fetchone()["id"]
                for t in tables[1:]:
                    cur.execute(
                        "INSERT INTO reservation_tables (reservation_id, table_id, booking_date, slot, active) VALUES (%s, %s, %s, '21:00', TRUE)",
                        (rid, t["id"], bdate),
                    )

        def attempt(i: int):
            return hold_table("akshay-nagar", bdate, "21:00", keep_open["seats"], f"Racer {i}")

        with ThreadPoolExecutor(max_workers=5) as ex:
            results = list(ex.map(attempt, range(5)))

        winners = [r for r in results if r["ok"] and r["data"].get("held") is True]
        losers = [r for r in results if r["ok"] and r["data"].get("held") is False]
        assert len(winners) == 1, f"Expected exactly 1 winner, got {len(winners)}: {results}"
        assert len(losers) == 4
    finally:
        _cleanup_date(bdate)
