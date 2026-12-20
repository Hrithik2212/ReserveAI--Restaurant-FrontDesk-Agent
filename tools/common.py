"""Shared helpers, IST clock, and uniform tool response envelope."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
QUIET_START_MIN = 22 * 60          # 22:00 IST
QUIET_END_MIN = 9 * 60 + 30        # 09:30 IST


def now_ist() -> datetime:
    return datetime.now(IST)


def ok_response(
    data: Any,
    *,
    thought_note: str = "",
    card_hint: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "ok": True,
        "data": data,
        "thought_note": thought_note,
        "card_hint": card_hint,
        "error": None,
    }


def err_response(message: str, *, thought_note: str = "", data: Any = None) -> dict[str, Any]:
    return {
        "ok": False,
        "data": data,
        "thought_note": thought_note or message,
        "card_hint": None,
        "error": message,
    }


def is_uuid(val: str | None) -> bool:
    if not val:
        return False
    try:
        uuid.UUID(str(val))
        return True
    except ValueError:
        return False


def resolve_venue(cur, venue_id_or_slug: str) -> dict[str, Any] | None:
    ref = str(venue_id_or_slug).strip()
    if is_uuid(ref):
        cur.execute("SELECT * FROM venues WHERE id = %s", (ref,))
    else:
        cur.execute(
            "SELECT * FROM venues WHERE LOWER(slug) = LOWER(%s) OR LOWER(venue_code) = LOWER(%s)",
            (ref, ref),
        )
    return cur.fetchone()


def resolve_user(cur, user_ref: str) -> dict[str, Any] | None:
    ref = str(user_ref).strip()
    if is_uuid(ref):
        cur.execute("SELECT * FROM users WHERE id = %s", (ref,))
    else:
        cur.execute(
            "SELECT * FROM users WHERE phone_or_handle = %s OR LOWER(name) = LOWER(%s)",
            (ref, ref),
        )
    return cur.fetchone()


def resolve_booking(cur, booking_ref: str) -> dict[str, Any] | None:
    ref = str(booking_ref).strip()
    if is_uuid(ref):
        cur.execute("SELECT * FROM reservations WHERE id = %s", (ref,))
    else:
        cur.execute("SELECT * FROM reservations WHERE UPPER(booking_code) = UPPER(%s)", (ref,))
    return cur.fetchone()


def shift_out_of_quiet_hours(dt: datetime) -> tuple[datetime, bool]:
    """Ensure non-transactional nudges respect 22:00–09:30 IST quiet hours."""
    local = dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)
    mins = local.hour * 60 + local.minute
    if mins >= QUIET_START_MIN:
        shifted = (local + timedelta(days=1)).replace(hour=9, minute=35, second=0, microsecond=0)
        return shifted, True
    if mins < QUIET_END_MIN:
        shifted = local.replace(hour=9, minute=35, second=0, microsecond=0)
        return shifted, True
    return local, False


def serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, uuid.UUID):
            out[k] = str(v)
        elif isinstance(v, datetime):
            out[k] = v.astimezone(IST).isoformat()
        elif hasattr(v, "isoformat"):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out
