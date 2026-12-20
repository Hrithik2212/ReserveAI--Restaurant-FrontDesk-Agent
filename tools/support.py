"""Support Mode & host-stand staff relay MCP tools."""

from __future__ import annotations

import random
from typing import Any

from db import get_conn
from .common import (
    err_response,
    is_uuid,
    ok_response,
    resolve_booking,
    resolve_user,
    resolve_venue,
    serialize_row,
)

SLA_BY_SEVERITY = {"critical": 5, "high": 10, "medium": 30, "low": 120}


def check_support_tickets(user_id: str, status: str | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            if status:
                cur.execute(
                    """
                    SELECT t.*, v.name AS venue_name
                    FROM support_tickets t
                    JOIN venues v ON v.id = t.venue_id
                    WHERE t.user_id = %s AND UPPER(t.status) = UPPER(%s)
                    ORDER BY t.created_at DESC
                    """,
                    (user["id"], status.strip()),
                )
            else:
                cur.execute(
                    """
                    SELECT t.*, v.name AS venue_name
                    FROM support_tickets t
                    JOIN venues v ON v.id = t.venue_id
                    WHERE t.user_id = %s
                    ORDER BY t.created_at DESC
                    """,
                    (user["id"],),
                )
            rows = [serialize_row(r) for r in cur.fetchall()]

    return ok_response(
        {"tickets": rows, "open_count": sum(1 for r in rows if r["status"] in ("OPEN", "ESCALATED"))},
        thought_note=f"Found {len(rows)} support ticket(s) for {user['name']}.",
    )


def create_support_ticket(
    user_id: str,
    venue_id_or_slug: str,
    category: str,
    severity: str,
    summary: str,
    reservation_id: str | None = None,
    preferred_followup: str | None = None,
) -> dict[str, Any]:
    sev = severity.lower().strip()
    if sev not in SLA_BY_SEVERITY:
        return err_response("severity must be low, medium, high, or critical")
    sla = SLA_BY_SEVERITY[sev]

    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            venue = resolve_venue(cur, venue_id_or_slug)
            if not venue:
                return err_response(f"Unknown venue: {venue_id_or_slug}")

            res_uuid = None
            if reservation_id:
                res = resolve_booking(cur, reservation_id)
                res_uuid = str(res["id"]) if res else None

            ticket_code = f"TK-{random.randint(3000, 9999)}"
            cur.execute("SELECT 1 FROM support_tickets WHERE ticket_code = %s", (ticket_code,))
            if cur.fetchone():
                ticket_code = f"TK-{random.randint(10000, 99999)}"

            assigned = "shift_manager" if sev in ("high", "critical") else "host_stand"
            status = "ESCALATED" if sev in ("high", "critical") else "OPEN"
            cur.execute(
                """
                INSERT INTO support_tickets (
                    ticket_code, user_id, venue_id, reservation_id, category, severity,
                    status, sla_minutes, preferred_followup, summary, assigned_to
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING *
                """,
                (ticket_code, user["id"], venue["id"], res_uuid, category.strip(), sev, status, sla, preferred_followup, summary.strip(), assigned),
            )
            ticket = serialize_row(cur.fetchone())

    card = {
        "type": "support_ticket",
        "ticketId": ticket_code,
        "outlet": venue["name"],
        "status": "Escalated to shift manager" if status == "ESCALATED" else "Logged with outlet host stand",
        "slaText": f"Callback / reply within {sla} mins",
        "summary": summary.strip(),
    }
    return ok_response(
        {"ticket": ticket},
        thought_note=f"Created ticket {ticket_code} (severity={sev}, SLA={sla}m) at {venue['name']}.",
        card_hint=card,
    )


def relay_staff_note(
    venue_id_or_slug: str,
    note_text: str,
    note_type: str = "host_stand",
    reservation_id: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    if not note_text.strip():
        return err_response("note_text cannot be empty")
    with get_conn() as conn:
        with conn.cursor() as cur:
            venue = resolve_venue(cur, venue_id_or_slug)
            if not venue:
                return err_response(f"Unknown venue: {venue_id_or_slug}")
            res_uuid = None
            if reservation_id:
                res = resolve_booking(cur, reservation_id)
                res_uuid = str(res["id"]) if res else None
            usr_uuid = None
            if user_id:
                u = resolve_user(cur, user_id)
                usr_uuid = str(u["id"]) if u else None
            cur.execute(
                """
                INSERT INTO staff_notes (venue_id, reservation_id, user_id, note_type, note_text)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING *
                """,
                (venue["id"], res_uuid, usr_uuid, note_type.strip(), note_text.strip()),
            )
            note = serialize_row(cur.fetchone())

    return ok_response(
        {"staff_note": note, "venue_name": venue["name"]},
        thought_note=f"Relayed {note_type} note to {venue['name']}.",
    )


def escalate_to_human(
    ticket_id_or_code: str,
    brief_summary: str,
    assigned_to: str = "shift_manager",
) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            ref = ticket_id_or_code.strip()
            if is_uuid(ref):
                cur.execute("SELECT * FROM support_tickets WHERE id = %s", (ref,))
            else:
                cur.execute("SELECT * FROM support_tickets WHERE UPPER(ticket_code) = UPPER(%s)", (ref,))
            tk = cur.fetchone()
            if not tk:
                return err_response(f"Support ticket not found: {ticket_id_or_code}")
            cur.execute(
                """
                UPDATE support_tickets
                SET status = 'ESCALATED', assigned_to = %s,
                    summary = %s, updated_at = NOW()
                WHERE id = %s
                RETURNING *
                """,
                (assigned_to.strip(), f"{tk['summary']} | Escalation brief: {brief_summary.strip()}", tk["id"]),
            )
            updated = serialize_row(cur.fetchone())

    return ok_response(
        {"escalated": True, "auto_replies_paused": True, "ticket": updated},
        thought_note=f"Escalated {updated['ticket_code']} to {assigned_to}; bot auto-replies paused.",
    )
