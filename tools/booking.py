"""Table-level booking MCP tools with atomic row locks, holds, and reminder cascades."""

from __future__ import annotations

import json
import random
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any

from db import get_conn
from .common import (
    IST,
    err_response,
    now_ist,
    ok_response,
    resolve_booking,
    resolve_user,
    resolve_venue,
    serialize_row,
)

HOLD_TTL_SECONDS = 300
SLOT_RE = re.compile(r"^\d{2}:\d{2}$")
VALID_SLOTS = [
    f"{h:02d}:{m:02d}"
    for h in range(11, 23)
    for m in (0, 30)
    if not (h == 22 and m > 30)
]


def _validate_date_slot(booking_date: str, slot: str) -> tuple[date, str] | str:
    try:
        d = date.fromisoformat(booking_date)
    except ValueError:
        return f"Invalid booking_date '{booking_date}'. Expected YYYY-MM-DD."
    if not SLOT_RE.match(slot) or slot not in VALID_SLOTS:
        return f"Invalid slot '{slot}'. Choose 30-min slots between 11:00 and 22:30."
    return d, slot


def _purge_expired_holds(cur, venue_id: str | None = None) -> int:
    if venue_id:
        cur.execute(
            """
            WITH exp AS (
                UPDATE reservations
                SET status = 'EXPIRED', updated_at = NOW()
                WHERE venue_id = %s AND status = 'HELD' AND hold_expires_at < NOW()
                RETURNING id
            )
            UPDATE reservation_tables rt SET active = FALSE
            FROM exp WHERE rt.reservation_id = exp.id
            """,
            (venue_id,),
        )
    else:
        cur.execute(
            """
            WITH exp AS (
                UPDATE reservations
                SET status = 'EXPIRED', updated_at = NOW()
                WHERE status = 'HELD' AND hold_expires_at < NOW()
                RETURNING id
            )
            UPDATE reservation_tables rt SET active = FALSE
            FROM exp WHERE rt.reservation_id = exp.id
            """
        )
    return cur.rowcount


def _select_tables(
    free_tables: list[dict[str, Any]],
    party_size: int,
    preferred_zone: str | None = None,
) -> list[dict[str, Any]]:
    """Prefer smallest single table fitting party_size; fall back to combinable tables in same zone."""
    zone_pref = preferred_zone.lower().strip() if preferred_zone else None

    # 1. Single table
    singles = [t for t in free_tables if t["seats"] >= party_size]
    if singles:
        singles.sort(key=lambda t: (0 if (zone_pref and zone_pref in t["zone"].lower()) else 1, t["seats"], t["table_code"]))
        return [singles[0]]

    # 2. Combinable tables within same zone
    by_zone: dict[str, list[dict[str, Any]]] = {}
    for t in free_tables:
        if t["combinable"]:
            by_zone.setdefault(t["zone"], []).append(t)

    zones = sorted(by_zone.keys(), key=lambda z: (0 if (zone_pref and zone_pref in z.lower()) else 1, z))
    for z in zones:
        combo = sorted(by_zone[z], key=lambda t: (-t["seats"], t["table_code"]))
        picked: list[dict[str, Any]] = []
        seats = 0
        for t in combo:
            picked.append(t)
            seats += t["seats"]
            if seats >= party_size:
                return picked
    return []


def _free_tables_for_slot(
    cur,
    venue_id: str,
    bdate: date,
    slot: str,
    *,
    exclude_reservation_id: str | None = None,
    for_update: bool = False,
) -> list[dict[str, Any]]:
    lock_clause = "FOR UPDATE" if for_update else ""
    cur.execute(
        f"SELECT id::text AS id, table_code, seats, zone, combinable FROM venue_tables WHERE venue_id = %s ORDER BY seats, table_code {lock_clause}",
        (venue_id,),
    )
    all_tables = cur.fetchall()

    if exclude_reservation_id:
        cur.execute(
            """
            SELECT DISTINCT table_id::text AS table_id
            FROM reservation_tables rt
            JOIN reservations r ON r.id = rt.reservation_id
            WHERE rt.booking_date = %s AND rt.slot = %s
              AND rt.active = TRUE
              AND r.venue_id = %s
              AND r.status IN ('HELD', 'CONFIRMED', 'MODIFIED')
              AND r.id <> %s
            """,
            (bdate, slot, venue_id, exclude_reservation_id),
        )
    else:
        cur.execute(
            """
            SELECT DISTINCT table_id::text AS table_id
            FROM reservation_tables rt
            JOIN reservations r ON r.id = rt.reservation_id
            WHERE rt.booking_date = %s AND rt.slot = %s
              AND rt.active = TRUE
              AND r.venue_id = %s
              AND r.status IN ('HELD', 'CONFIRMED', 'MODIFIED')
            """,
            (bdate, slot, venue_id),
        )
    taken = {row["table_id"] for row in cur.fetchall()}
    return [t for t in all_tables if t["id"] not in taken]


def _schedule_reminders(cur, reservation: dict[str, Any], venue: dict[str, Any]) -> list[dict[str, Any]]:
    slot_dt = datetime.fromisoformat(f"{reservation['booking_date']}T{reservation['slot']}:00").replace(tzinfo=IST)
    t_60 = slot_dt - timedelta(minutes=60)
    jitter_min = random.Random(str(reservation["id"]) + str(reservation["slot_version"])).randint(4, 10)
    t_tight = slot_dt - timedelta(minutes=jitter_min)
    grace_end = (slot_dt + timedelta(minutes=15)).strftime("%H:%M")

    # Demo rule: T = slot_time; schedule POST_VISIT_FEEDBACK at T + 3-4h ± 2 min (178..242 min).
    fb_rng = random.Random(f"{reservation['id']}:{reservation['slot_version']}:feedback")
    fb_offset_min = fb_rng.randint(180, 240) + fb_rng.randint(-2, 2)
    t_feedback = slot_dt + timedelta(minutes=fb_offset_min)

    slot_version = reservation["slot_version"]
    jobs = [
        (
            "PRE_ARRIVAL_REMINDER",
            f"reminder60:{reservation['id']}:v{slot_version}",
            t_60,
            {
                "venue": venue["name"],
                "booking_code": reservation["booking_code"],
                "grace_until": grace_end,
                "slot_version": slot_version,
                "window": "T-60m",
            },
        ),
        (
            "PRE_ARRIVAL_HEADSUP",
            f"remindertight:{reservation['id']}:v{slot_version}",
            t_tight,
            {
                "venue": venue["name"],
                "booking_code": reservation["booking_code"],
                "grace_until": grace_end,
                "slot_version": slot_version,
                "window": f"T-{jitter_min}m",
            },
        ),
        (
            "POST_VISIT_FEEDBACK",
            f"feedback:{reservation['id']}:v{slot_version}",
            t_feedback,
            {
                "venue": venue["name"],
                "booking_code": reservation["booking_code"],
                "slot_version": slot_version,
                "window": f"T+{fb_offset_min}m",
            },
        ),
    ]
    created: list[dict[str, Any]] = []
    for ev_type, key, run_at, payload in jobs:
        cur.execute(
            """
            INSERT INTO scheduled_events (user_id, reservation_id, event_type, idempotency_key, run_at, status, payload)
            VALUES (%s, %s, %s, %s, %s, 'PENDING', %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING id::text AS id, event_type, idempotency_key, run_at, status
            """,
            (reservation["user_id"], reservation["id"], ev_type, key, run_at, json.dumps(payload)),
        )
        row = cur.fetchone()
        if row:
            created.append(serialize_row(row))
    return created


def check_availability(
    venue_id_or_slug: str,
    booking_date: str,
    slot: str,
    party_size: int,
    preferred_zone: str | None = None,
) -> dict[str, Any]:
    parsed = _validate_date_slot(booking_date, slot)
    if isinstance(parsed, str):
        return err_response(parsed)
    if party_size < 1:
        return err_response("party_size must be at least 1")
    bdate, norm_slot = parsed

    with get_conn() as conn:
        with conn.cursor() as cur:
            venue = resolve_venue(cur, venue_id_or_slug)
            if not venue:
                return err_response(f"Unknown venue: {venue_id_or_slug}")
            _purge_expired_holds(cur, str(venue["id"]))
            free = _free_tables_for_slot(cur, str(venue["id"]), bdate, norm_slot)
            assigned = _select_tables(free, party_size, preferred_zone)

            nearby: list[str] = []
            if not assigned:
                idx = VALID_SLOTS.index(norm_slot)
                for offset in (-2, -1, 1, 2):
                    ni = idx + offset
                    if 0 <= ni < len(VALID_SLOTS):
                        cand = VALID_SLOTS[ni]
                        if _select_tables(_free_tables_for_slot(cur, str(venue["id"]), bdate, cand), party_size, preferred_zone):
                            nearby.append(cand)

    free_seats = sum(t["seats"] for t in free)
    available = bool(assigned)
    return ok_response(
        {
            "available": available,
            "venue_id": str(venue["id"]),
            "venue_slug": venue["slug"],
            "venue_name": venue["name"],
            "booking_date": bdate.isoformat(),
            "slot": norm_slot,
            "party_size": party_size,
            "suggested_tables": assigned,
            "free_table_count": len(free),
            "free_seats_total": free_seats,
            "nearby_open_slots": nearby,
        },
        thought_note=(
            f"{venue['name']} has {', '.join(t['table_code'] for t in assigned)} open at {norm_slot}."
            if available
            else f"{venue['name']} is full for {party_size} at {norm_slot}. Nearby open: {nearby or 'none'}."
        ),
    )


def hold_table(
    venue_id_or_slug: str,
    booking_date: str,
    slot: str,
    party_size: int,
    guest_name: str,
    user_id: str | None = None,
    guest_phone: str | None = None,
    preferred_zone: str | None = None,
    dietary_note: str | None = None,
    occasion_note: str | None = None,
    hold_ttl_seconds: int = HOLD_TTL_SECONDS,
) -> dict[str, Any]:
    parsed = _validate_date_slot(booking_date, slot)
    if isinstance(parsed, str):
        return err_response(parsed)
    if party_size < 1:
        return err_response("party_size must be at least 1")
    bdate, norm_slot = parsed

    with get_conn() as conn:
        with conn.cursor() as cur:
            venue = resolve_venue(cur, venue_id_or_slug)
            if not venue:
                return err_response(f"Unknown venue: {venue_id_or_slug}")
            vid = str(venue["id"])

            # Resolve or create lightweight guest user record.
            user = resolve_user(cur, user_id or guest_phone or "+919845011111")
            if not user:
                cur.execute(
                    """
                    INSERT INTO users (phone_or_handle, channel, name)
                    VALUES (%s, 'web', %s)
                    RETURNING *
                    """,
                    (guest_phone or f"guest-{uuid.uuid4().hex[:8]}", guest_name),
                )
                user = cur.fetchone()
                cur.execute("INSERT INTO peer_cards (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (user["id"],))

            # Atomic table-level lock prevents race-condition double booking.
            _purge_expired_holds(cur, vid)
            free = _free_tables_for_slot(cur, vid, bdate, norm_slot, for_update=True)
            picked = _select_tables(free, party_size, preferred_zone)
            if not picked:
                return ok_response(
                    {"held": False, "reason": f"No free table(s) for {party_size} at {venue['name']} on {bdate} {norm_slot}."},
                    thought_note=f"Could not hold at {venue['name']} — slot full for party of {party_size}.",
                )

            area_tag = re.sub(r"[^A-Z]", "", venue["area"].upper())[:3] or "GFH"
            code = f"GFH-{area_tag}-{random.randint(1000, 9999)}"
            # Guarantee uniqueness on rare random collision.
            cur.execute("SELECT 1 FROM reservations WHERE booking_code = %s", (code,))
            if cur.fetchone():
                code = f"GFH-{area_tag}-{uuid.uuid4().hex[:5].upper()}"

            expires_at = now_ist() + timedelta(seconds=hold_ttl_seconds)
            cur.execute(
                """
                INSERT INTO reservations (
                    booking_code, user_id, venue_id, guest_name, guest_phone,
                    booking_date, slot, party_size, status, hold_expires_at,
                    dietary_note, occasion_note
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'HELD',%s,%s,%s)
                RETURNING *
                """,
                (
                    code, user["id"], vid, guest_name, guest_phone or user["phone_or_handle"],
                    bdate, norm_slot, party_size, expires_at, dietary_note, occasion_note,
                ),
            )
            res = cur.fetchone()
            for t in picked:
                cur.execute(
                    """
                    INSERT INTO reservation_tables (reservation_id, table_id, booking_date, slot, active)
                    VALUES (%s, %s, %s, %s, TRUE)
                    """,
                    (res["id"], t["id"], bdate, norm_slot),
                )

    table_labels = ", ".join(f"{t['table_code']} ({t['zone']})" for t in picked)
    preview_header = (
        venue["name"]
        if venue["area"].lower() in venue["name"].lower()
        else f"{venue['name']} — {venue['area']}"
    )
    hold_doc = {
        "type": "attachment_doc",
        "badge": "HOLD",
        "title": "Reservation summary",
        "subtitle": venue["name"],
        "previewHeader": preview_header,
        "previewSubheader": f"Table {table_labels} · Party of {party_size} · {bdate.isoformat()} {norm_slot}",
        "metaLines": [
            f"Guest: {guest_name} · Code: {code} · Hold expires in {hold_ttl_seconds // 60} min",
            f"Dietary note: {dietary_note}" if dietary_note else "No dietary note flagged",
        ],
    }
    return ok_response(
        {
            "held": True,
            "reservation": serialize_row(res),
            "booking_id": str(res["id"]),
            "booking_code": code,
            "venue_name": venue["name"],
            "assigned_tables": picked,
            "expires_in_seconds": hold_ttl_seconds,
        },
        thought_note=f"Placed {hold_ttl_seconds}s atomic hold {code} on Table {table_labels} at {venue['name']}.",
        card_hint=hold_doc,
    )


def confirm_booking(booking_id_or_code: str) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            _purge_expired_holds(cur)
            res = resolve_booking(cur, booking_id_or_code)
            if not res:
                return err_response(f"Booking not found: {booking_id_or_code}")
            cur.execute("SELECT * FROM venues WHERE id = %s", (res["venue_id"],))
            venue = cur.fetchone()

            if res["status"] == "EXPIRED":
                return err_response("Hold expired; please place a new hold.")
            if res["status"] == "CANCELLED":
                return err_response("Booking was cancelled.")

            # Idempotent: already confirmed returns cleanly without duplicating events.
            already_confirmed = res["status"] in ("CONFIRMED", "MODIFIED")
            if not already_confirmed:
                cur.execute(
                    """
                    UPDATE reservations
                    SET status = 'CONFIRMED', hold_expires_at = NULL, updated_at = NOW()
                    WHERE id = %s
                    RETURNING *
                    """,
                    (res["id"],),
                )
                res = cur.fetchone()
                cur.execute(
                    """
                    INSERT INTO attribution_events (user_id, reservation_id, source_trigger, stage, revenue_inr)
                    VALUES (%s, %s, 'USER_MESSAGE', 'CONFIRMED', 0)
                    """,
                    (res["user_id"], res["id"]),
                )

            jobs = _schedule_reminders(cur, res, venue)
            cur.execute(
                """
                SELECT vt.table_code, vt.seats, vt.zone
                FROM reservation_tables rt
                JOIN venue_tables vt ON vt.id = rt.table_id
                WHERE rt.reservation_id = %s AND rt.active = TRUE
                ORDER BY vt.table_code
                """,
                (res["id"],),
            )
            tables = cur.fetchall()

    slot_dt = datetime.fromisoformat(f"{res['booking_date']}T{res['slot']}:00").replace(tzinfo=IST)
    grace_str = (slot_dt + timedelta(minutes=15)).strftime("%H:%M")
    pass_card = {
        "type": "booking_pass",
        "code": res["booking_code"],
        "outlet": venue["name"],
        "address": venue["address"],
        "dateLabel": res["booking_date"].isoformat(),
        "timeLabel": res["slot"],
        "partySize": res["party_size"],
        "holdWindow": f"Held till {grace_str}",
        "dietaryNote": res.get("dietary_note"),
        "status": "CONFIRMED",
    }
    return ok_response(
        {
            "confirmed": True,
            "idempotent_replay": already_confirmed,
            "booking_id": str(res["id"]),
            "booking_code": res["booking_code"],
            "venue_name": venue["name"],
            "status": res["status"],
            "assigned_tables": tables,
            "scheduled_reminders": jobs,
            "grace_until": grace_str,
        },
        thought_note=f"Confirmed {res['booking_code']} at {venue['name']}; {len(jobs)} reminder(s) queued.",
        card_hint=pass_card,
    )


def modify_booking(
    booking_id_or_code: str,
    new_date: str | None = None,
    new_slot: str | None = None,
    new_party_size: int | None = None,
    preferred_zone: str | None = None,
) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            _purge_expired_holds(cur)
            res = resolve_booking(cur, booking_id_or_code)
            if not res or res["status"] not in ("HELD", "CONFIRMED", "MODIFIED"):
                return err_response(f"Active booking not found: {booking_id_or_code}")

            target_date_str = new_date or res["booking_date"].isoformat()
            target_slot_str = new_slot or res["slot"]
            target_size = new_party_size or res["party_size"]
            parsed = _validate_date_slot(target_date_str, target_slot_str)
            if isinstance(parsed, str):
                return err_response(parsed)
            if target_size < 1:
                return err_response("new_party_size must be at least 1")
            bdate, norm_slot = parsed

            vid = str(res["venue_id"])
            rid = str(res["id"])
            free = _free_tables_for_slot(cur, vid, bdate, norm_slot, exclude_reservation_id=rid, for_update=True)
            picked = _select_tables(free, target_size, preferred_zone)
            if not picked:
                return ok_response(
                    {"modified": False, "reason": f"No table(s) open for {target_size} on {bdate} at {norm_slot}."},
                    thought_note=f"Could not modify {res['booking_code']} — requested slot unavailable.",
                )

            cur.execute("DELETE FROM reservation_tables WHERE reservation_id = %s", (rid,))
            for t in picked:
                cur.execute(
                    """
                    INSERT INTO reservation_tables (reservation_id, table_id, booking_date, slot, active)
                    VALUES (%s, %s, %s, %s, TRUE)
                    """,
                    (rid, t["id"], bdate, norm_slot),
                )

            new_version = res["slot_version"] + 1
            new_status = "MODIFIED" if res["status"] in ("CONFIRMED", "MODIFIED") else "HELD"
            cur.execute(
                """
                UPDATE reservations
                SET booking_date = %s, slot = %s, party_size = %s,
                    slot_version = %s, status = %s, updated_at = NOW()
                WHERE id = %s
                RETURNING *
                """,
                (bdate, norm_slot, target_size, new_version, new_status, rid),
            )
            updated = cur.fetchone()
            cur.execute("SELECT * FROM venues WHERE id = %s", (vid,))
            venue = cur.fetchone()

            # Cancel old pending reminders and enqueue fresh ones for the new slot version.
            cur.execute(
                """
                UPDATE scheduled_events
                SET status = 'CANCELLED', updated_at = NOW()
                WHERE reservation_id = %s AND status = 'PENDING'
                """,
                (rid,),
            )
            cancelled_count = cur.rowcount
            new_jobs = _schedule_reminders(cur, updated, venue) if new_status == "MODIFIED" else []

    return ok_response(
        {
            "modified": True,
            "booking_id": rid,
            "booking_code": updated["booking_code"],
            "booking_date": bdate.isoformat(),
            "slot": norm_slot,
            "party_size": target_size,
            "slot_version": new_version,
            "assigned_tables": picked,
            "cancelled_reminders": cancelled_count,
            "rescheduled_reminders": new_jobs,
        },
        thought_note=f"Modified {updated['booking_code']} to {bdate} {norm_slot} (v{new_version}); cancelled {cancelled_count} old reminder(s), queued {len(new_jobs)}.",
    )


def cancel_booking(booking_id_or_code: str, reason: str | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            res = resolve_booking(cur, booking_id_or_code)
            if not res:
                return err_response(f"Booking not found: {booking_id_or_code}")
            rid = str(res["id"])
            cur.execute(
                "UPDATE reservations SET status = 'CANCELLED', updated_at = NOW() WHERE id = %s",
                (rid,),
            )
            cur.execute("UPDATE reservation_tables SET active = FALSE WHERE reservation_id = %s", (rid,))
            cur.execute(
                """
                UPDATE scheduled_events
                SET status = 'CANCELLED', updated_at = NOW()
                WHERE reservation_id = %s AND status = 'PENDING'
                """,
                (rid,),
            )
            cancelled_jobs = cur.rowcount

    return ok_response(
        {
            "cancelled": True,
            "booking_id": rid,
            "booking_code": res["booking_code"],
            "reason": reason,
            "cancelled_reminders": cancelled_jobs,
        },
        thought_note=f"Cancelled {res['booking_code']}, released table(s), and cancelled {cancelled_jobs} reminder(s).",
    )


def get_booking(booking_id_or_code: str) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            _purge_expired_holds(cur)
            res = resolve_booking(cur, booking_id_or_code)
            if not res:
                return err_response(f"Booking not found: {booking_id_or_code}")
            cur.execute("SELECT name, slug, area, address FROM venues WHERE id = %s", (res["venue_id"],))
            venue = cur.fetchone()
            cur.execute(
                """
                SELECT vt.table_code, vt.seats, vt.zone
                FROM reservation_tables rt
                JOIN venue_tables vt ON vt.id = rt.table_id
                WHERE rt.reservation_id = %s AND rt.active = TRUE
                ORDER BY vt.table_code
                """,
                (res["id"],),
            )
            tables = cur.fetchall()
            cur.execute(
                "SELECT note_type, note_text, acknowledged, created_at FROM staff_notes WHERE reservation_id = %s ORDER BY created_at DESC",
                (res["id"],),
            )
            notes = [serialize_row(n) for n in cur.fetchall()]

    data = serialize_row(res)
    data["venue"] = venue
    data["assigned_tables"] = tables
    data["staff_notes"] = notes
    return ok_response(data, thought_note=f"Loaded booking {data['booking_code']} ({data['status']}).")
