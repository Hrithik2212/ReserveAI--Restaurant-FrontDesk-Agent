"""Durable PostgreSQL-backed scheduler worker for system-scheduled triggers.

Handles:
- Pre-arrival reminders (``PRE_ARRIVAL_REMINDER``, ``PRE_ARRIVAL_HEADSUP``)
- Post-visit feedback check-ins (``POST_VISIT_FEEDBACK``)

Every event re-verifies reservation status, ``slot_version`` freshness, and
(for feedback) open support tickets right before firing. Eligible events are
sent to ``PolicyOrchestrator`` as a transient ``role="system"`` instruction
with personalized guest context so the bot drafts and persists a warm,
natural outbound message.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from agent.compat import coerce_ist_iso, now_ist_datetime
from agent.prompts.context import (
    PeerCardContext,
    SessionStateContext,
    TurnEnvelope,
)
from agent.prompts.orchestrator import PolicyOrchestrator
from agent.prompts.policy import Channel, TriggerType
from agent.service import (
    _build_thought_trace,
    _dedupe_card_hints,
    _load_guest_contexts,
    _reconstruct_llm_history,
    build_user_driven_tool_schemas,
    make_db_tool_executor,
    resolve_llm_client,
)
from db import get_conn
from tools.common import IST, is_uuid, serialize_row

PRE_ARRIVAL_TYPES = frozenset({"PRE_ARRIVAL_REMINDER", "PRE_ARRIVAL_HEADSUP"})
CANCELLED_RES_STATUSES = frozenset({"CANCELLED", "EXPIRED", "NO_SHOW"})


def _as_trigger_type(event_type: str) -> TriggerType:
    normalized = (event_type or "").upper().strip()
    try:
        return TriggerType(normalized)
    except ValueError:
        return TriggerType.PRE_ARRIVAL_REMINDER


def _parse_payload(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}
    return {}


def check_event_eligibility(
    cur,
    event: dict[str, Any],
) -> tuple[str, dict[str, Any] | None, str]:
    """Re-verify whether a PENDING scheduled event may fire right now.

    Returns ``(action, reservation, reason)`` where ``action`` is one of:
    - ``"fire"``: eligible to dispatch to the bot
    - ``"cancel"``: booking cancelled/expired/no-show/missing or stale slot_version
    - ``"skip"``: suppressed by policy (e.g. open support ticket on feedback)
    """
    ev_type = str(event.get("event_type") or "").upper().strip()
    payload = _parse_payload(event.get("payload"))
    res_id = event.get("reservation_id")

    if not res_id:
        return "fire", None, "no_reservation_link"

    cur.execute(
        """
        SELECT r.*, v.name AS venue_name, v.area AS venue_area,
               v.slug AS venue_slug, v.address AS venue_address
        FROM reservations r
        JOIN venues v ON v.id = r.venue_id
        WHERE r.id = %s
        """,
        (res_id,),
    )
    res = cur.fetchone()
    if not res:
        return "cancel", None, "reservation_missing"

    status = str(res.get("status") or "").upper()
    if status in CANCELLED_RES_STATUSES:
        return "cancel", res, f"reservation_{status.lower()}"

    expected_version = payload.get("slot_version")
    if expected_version is not None and int(expected_version) != int(res.get("slot_version") or 1):
        return "cancel", res, "stale_slot_version"

    if ev_type in PRE_ARRIVAL_TYPES and status not in ("CONFIRMED", "MODIFIED"):
        return "cancel", res, f"pre_arrival_ineligible_status_{status.lower()}"

    if ev_type == "POST_VISIT_FEEDBACK":
        if status not in ("CONFIRMED", "MODIFIED", "SEATED", "COMPLETED"):
            return "cancel", res, f"feedback_ineligible_status_{status.lower()}"
        cur.execute(
            """
            SELECT 1 FROM support_tickets
            WHERE reservation_id = %s AND status IN ('OPEN', 'ESCALATED')
            LIMIT 1
            """,
            (res["id"],),
        )
        if cur.fetchone():
            return "skip", res, "open_support_ticket"

    return "fire", res, "eligible"


def _load_receipt_items(cur, reservation_id: str) -> list[str]:
    cur.execute(
        """
        SELECT mi.name, ri.qty
        FROM receipts rc
        JOIN receipt_items ri ON ri.receipt_id = rc.id
        JOIN menu_items mi ON mi.id = ri.menu_item_id
        WHERE rc.reservation_id = %s
        ORDER BY rc.paid_at DESC, mi.name ASC
        LIMIT 8
        """,
        (reservation_id,),
    )
    items: list[str] = []
    for row in cur.fetchall():
        qty = int(row.get("qty") or 1)
        name = str(row.get("name") or "").strip()
        if name:
            items.append(f"{qty}x {name}" if qty > 1 else name)
    return items


def _build_trigger_payload(
    cur,
    event: dict[str, Any],
    reservation: dict[str, Any] | None,
    peer_card: PeerCardContext,
) -> dict[str, Any]:
    raw_payload = _parse_payload(event.get("payload"))
    ev_type = str(event.get("event_type") or "").upper().strip()

    payload: dict[str, Any] = {
        "event_id": str(event["id"]),
        "event_type": ev_type,
        "window": raw_payload.get("window"),
        "guest_name": peer_card.name,
        "favorite_dishes": peer_card.favorite_dishes[:5],
        "dietary_summary": peer_card.dietary_summary[:6],
        "companions_diet": peer_card.companions_diet[:5],
    }

    if reservation is not None:
        slot_dt = datetime.fromisoformat(
            f"{reservation['booking_date']}T{reservation['slot']}:00"
        ).replace(tzinfo=IST)
        grace_until = raw_payload.get("grace_until") or (
            slot_dt + timedelta(minutes=15)
        ).strftime("%H:%M")

        payload.update(
            {
                "booking_code": reservation["booking_code"],
                "venue": reservation["venue_name"],
                "area": reservation["venue_area"],
                "booking_date": reservation["booking_date"].isoformat()
                if hasattr(reservation["booking_date"], "isoformat")
                else str(reservation["booking_date"]),
                "slot": reservation["slot"],
                "party_size": int(reservation["party_size"]),
                "grace_until": grace_until,
                "dietary_note": reservation.get("dietary_note"),
                "occasion_note": reservation.get("occasion_note"),
            }
        )
        if ev_type == "POST_VISIT_FEEDBACK":
            ordered_items = _load_receipt_items(cur, str(reservation["id"]))
            if ordered_items:
                payload["ordered_items"] = ordered_items
    elif raw_payload:
        payload.update(raw_payload)

    return payload


def _compose_system_instruction(event_type: str, payload: dict[str, Any]) -> str:
    ev_type = event_type.upper().strip()
    guest = payload.get("guest_name") or "there"
    venue = payload.get("venue") or "GoodFoods Hearth"
    slot = payload.get("slot") or ""
    booking_code = payload.get("booking_code") or ""
    party_size = payload.get("party_size") or ""
    grace_until = payload.get("grace_until") or ""
    dietary_note = payload.get("dietary_note")
    occasion_note = payload.get("occasion_note")
    ordered_items = payload.get("ordered_items") or []

    details = [
        f"guest={guest}",
        f"venue={venue}",
    ]
    if booking_code:
        details.append(f"booking_code={booking_code}")
    if slot:
        details.append(f"slot={slot}")
    if party_size:
        details.append(f"party_size={party_size}")
    if grace_until:
        details.append(f"hold_until={grace_until}")
    if dietary_note:
        details.append(f"dietary_note={dietary_note}")
    if occasion_note:
        details.append(f"occasion_note={occasion_note}")
    if ordered_items:
        details.append(f"ordered_items={', '.join(ordered_items)}")

    context_line = "; ".join(details)

    if ev_type == "PRE_ARRIVAL_HEADSUP":
        return (
            f"[SYSTEM TRIGGER: {ev_type}] Remind {guest} warmly that their table is coming up "
            f"shortly ({payload.get('window') or 'soon'}) with personalized details ({context_line}). "
            "Mention the 15-minute hold window (till hold_until) and invite a quick reply if they're "
            "running late. Keep it to 1-2 short, natural text lines. Do not mention this system trigger."
        )
    if ev_type == "PRE_ARRIVAL_REMINDER":
        return (
            f"[SYSTEM TRIGGER: {ev_type}] Send {guest} a friendly pre-arrival reminder with "
            f"personalized details ({context_line}). Include the outlet, time, party size, booking "
            "code, and the 15-minute hold window (till hold_until). Weave in any dietary or occasion "
            "note naturally if present. Keep it to 1-2 short, natural text lines. Do not mention this system trigger."
        )
    if ev_type == "POST_VISIT_FEEDBACK":
        if ordered_items:
            dish_hint = f"Reference their ordered items ({', '.join(ordered_items)}) naturally."
        else:
            dish_hint = (
                "No itemized receipt is attached — do NOT invent dishes they ordered; "
                "reference their visit to the outlet warmly instead."
            )
        return (
            f"[SYSTEM TRIGGER: {ev_type}] Check in warmly with {guest} after their visit "
            f"({context_line}) to ask how everything went. {dish_hint} "
            "Keep it to 1-2 short, natural text lines (never ask for a robotic 1-5 score). "
            "Do not mention this system trigger."
        )
    return (
        f"[SYSTEM TRIGGER: {ev_type}] Send a short, warm, personalized follow-up to {guest} "
        f"using ({context_line}). Do not mention this system trigger."
    )


def _resolve_target_conversation(cur, user_id: str, venue_name: str | None = None) -> tuple[str, list[dict[str, Any]]]:
    cur.execute(
        """
        SELECT id::text AS id
        FROM conversations
        WHERE user_id = %s
        ORDER BY last_updated_at DESC
        LIMIT 1
        """,
        (user_id,),
    )
    conv = cur.fetchone()
    if conv:
        conv_id = conv["id"]
        cur.execute(
            """
            SELECT id::text AS id, sender, mode, text, tool_context, created_at
            FROM messages
            WHERE conversation_id = %s
            ORDER BY created_at ASC, id ASC
            """,
            (conv_id,),
        )
        return conv_id, cur.fetchall()

    now = now_ist_datetime()
    thread_key = f"proactive-{uuid.uuid4().hex[:12]}"
    title = f"GoodFoods Hearth · {venue_name}" if venue_name else "GoodFoods Hearth"
    cur.execute(
        """
        INSERT INTO conversations (user_id, thread_key, title, subtitle, scenario_key, mode, last_updated_at, created_at)
        VALUES (%s, %s, %s, 'Reservation update', 'pre_arrival', 'concierge', %s, %s)
        RETURNING id::text AS id
        """,
        (user_id, thread_key, title, now, now),
    )
    return cur.fetchone()["id"], []


def fire_scheduled_event(
    event_id: str,
    *,
    force: bool = False,
    channel: Channel = "web",
    llm_client: Any = None,
) -> dict[str, Any]:
    """Check eligibility and fire a single PENDING scheduled event via the bot."""
    if not is_uuid(event_id):
        raise ValueError("Invalid event_id UUID.")

    now_dt = now_ist_datetime()

    # 1. Load event, re-check cancellation / staleness / support ticket eligibility,
    #    and prepare personalized context before calling the LLM.
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM scheduled_events WHERE id = %s FOR UPDATE", (event_id,))
            event = cur.fetchone()
            if not event:
                raise LookupError(f"Scheduled event not found: {event_id}")

            if event["status"] != "PENDING":
                return {
                    "eventId": str(event["id"]),
                    "eventType": event["event_type"],
                    "status": event["status"],
                    "action": "noop",
                    "reason": f"already_{event['status'].lower()}",
                }

            if not force and event["run_at"] > now_dt:
                return {
                    "eventId": str(event["id"]),
                    "eventType": event["event_type"],
                    "status": "PENDING",
                    "action": "deferred",
                    "reason": "not_due_yet",
                }

            action, reservation, reason = check_event_eligibility(cur, event)
            if action == "cancel":
                cur.execute(
                    "UPDATE scheduled_events SET status = 'CANCELLED', updated_at = NOW() WHERE id = %s",
                    (event_id,),
                )
                return {
                    "eventId": str(event["id"]),
                    "eventType": event["event_type"],
                    "status": "CANCELLED",
                    "action": "cancelled",
                    "reason": reason,
                }
            if action == "skip":
                cur.execute(
                    "UPDATE scheduled_events SET status = 'SKIPPED', updated_at = NOW() WHERE id = %s",
                    (event_id,),
                )
                return {
                    "eventId": str(event["id"]),
                    "eventType": event["event_type"],
                    "status": "SKIPPED",
                    "action": "skipped",
                    "reason": reason,
                }

            user_id = str(event["user_id"])
            ev_type = str(event["event_type"]).upper().strip()
            peer_card, session_state = _load_guest_contexts(cur, user_id)
            trigger_payload = _build_trigger_payload(cur, event, reservation, peer_card)
            system_instruction = _compose_system_instruction(ev_type, trigger_payload)
            conv_id, prior_rows = _resolve_target_conversation(
                cur,
                user_id,
                trigger_payload.get("venue"),
            )
            prior_history = _reconstruct_llm_history(prior_rows)
            reservation_id = str(event["reservation_id"]) if event.get("reservation_id") else None

    # 2. Invoke PolicyOrchestrator with TriggerType + transient role="system" instruction.
    client = llm_client if llm_client is not None else resolve_llm_client(session_id=conv_id)
    active_provider = str(getattr(client, "provider_name", None) or "unknown")
    active_model = str(getattr(client, "model", None) or "unknown")

    orchestrator = PolicyOrchestrator(
        llm_client=client,
        tool_schemas=build_user_driven_tool_schemas(),
        tool_executor=make_db_tool_executor(user_id, ""),
    )
    envelope = TurnEnvelope(
        channel=channel,
        trigger=_as_trigger_type(ev_type),
        now_ist=now_dt,
        trigger_payload=trigger_payload,
    )
    result = orchestrator.run_turn(
        system_instruction,
        history=prior_history,
        peer_card=peer_card,
        session_state=session_state,
        envelope=envelope,
        previous_mode="concierge",
    )

    active_provider = str(getattr(client, "provider_name", None) or active_provider)
    active_model = str(getattr(client, "model", None) or active_model)

    bubbles_text = [b for b in result.output.bubbles if b.strip()] or [result.output.text]
    deduped_cards = _dedupe_card_hints(result.card_hints)
    thought_trace = _build_thought_trace(result, provider_name=active_provider, model_id=active_model)
    if thought_trace is not None:
        thought_trace["label"] = f"Proactive · {ev_type} · {active_model}"
        thought_trace["steps"].insert(
            0,
            {"tool": "scheduler_guard", "note": f"Verified booking active ({reason}). Sent system trigger."},
        )

    sent_base_dt = now_ist_datetime()
    saved_bubbles: list[dict[str, Any]] = []

    # 3. Persist drafted agent message(s), mark event SENT, update conversation, log attribution.
    with get_conn() as conn:
        with conn.cursor() as cur:
            # Final race-safety guard: make sure the booking wasn't cancelled during LLM inference.
            cur.execute("SELECT * FROM scheduled_events WHERE id = %s FOR UPDATE", (event_id,))
            latest_ev = cur.fetchone()
            if not latest_ev or latest_ev["status"] != "PENDING":
                return {
                    "eventId": str(event_id),
                    "eventType": ev_type,
                    "status": latest_ev["status"] if latest_ev else "MISSING",
                    "action": "noop",
                    "reason": "status_changed_during_generation",
                }

            post_action, _, post_reason = check_event_eligibility(cur, latest_ev)
            if post_action != "fire":
                new_status = "CANCELLED" if post_action == "cancel" else "SKIPPED"
                cur.execute(
                    "UPDATE scheduled_events SET status = %s, updated_at = NOW() WHERE id = %s",
                    (new_status, event_id),
                )
                return {
                    "eventId": str(event_id),
                    "eventType": ev_type,
                    "status": new_status,
                    "action": post_action + ("led" if post_action == "cancel" else "ped"),
                    "reason": f"post_check_{post_reason}",
                }

            total_bubbles = len(bubbles_text)
            for idx, btext in enumerate(bubbles_text):
                bdt = sent_base_dt + timedelta(milliseconds=idx)
                card_for_bubble = deduped_cards[0] if (idx == total_bubbles - 1 and deduped_cards) else None
                cur.execute(
                    """
                    INSERT INTO messages (
                        conversation_id, sender, mode, text, card_payload, thought_trace,
                        tool_context, model_id, provider, created_at
                    )
                    VALUES (%s, 'agent', %s, %s, %s::jsonb, %s::jsonb, '[]'::jsonb, %s, %s, %s)
                    RETURNING id::text AS id, created_at
                    """,
                    (
                        conv_id,
                        result.final_mode,
                        btext,
                        json.dumps(card_for_bubble) if card_for_bubble is not None else None,
                        json.dumps(thought_trace) if idx == 0 and thought_trace is not None else None,
                        active_model,
                        active_provider,
                        bdt,
                    ),
                )
                row = cur.fetchone()
                bobj: dict[str, Any] = {
                    "id": row["id"],
                    "text": btext,
                    "createdAt": coerce_ist_iso(row["created_at"]),
                }
                if card_for_bubble is not None:
                    bobj["card"] = card_for_bubble
                saved_bubbles.append(bobj)

            last_dt = sent_base_dt + timedelta(milliseconds=max(0, total_bubbles - 1))
            subtitle_snippet = bubbles_text[-1][:80]
            cur.execute(
                """
                UPDATE conversations
                SET subtitle = %s,
                    unread_count = unread_count + 1,
                    last_updated_at = %s
                WHERE id = %s
                """,
                (subtitle_snippet, last_dt, conv_id),
            )
            cur.execute(
                "UPDATE scheduled_events SET status = 'SENT', updated_at = NOW() WHERE id = %s",
                (event_id,),
            )
            cur.execute(
                """
                INSERT INTO attribution_events (user_id, reservation_id, source_trigger, stage, revenue_inr, meta)
                VALUES (%s, %s, %s, 'SENT', 0, %s::jsonb)
                """,
                (
                    user_id,
                    reservation_id,
                    ev_type,
                    json.dumps({"event_id": str(event_id), "conversation_id": conv_id}),
                ),
            )

    return {
        "eventId": str(event_id),
        "eventType": ev_type,
        "status": "SENT",
        "action": "sent",
        "reason": reason,
        "conversationId": conv_id,
        "agentTurn": {
            "id": f"turn-{saved_bubbles[0]['id']}",
            "sender": "agent",
            "mode": result.final_mode,
            "modelId": active_model,
            "provider": active_provider,
            "thought": thought_trace,
            "bubbles": saved_bubbles,
        },
        "triggerPayload": trigger_payload,
    }


def process_due_events(
    limit: int = 10,
    *,
    llm_client: Any = None,
) -> dict[str, Any]:
    """Claim due PENDING events with ``FOR UPDATE SKIP LOCKED`` and process them."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text AS id
                FROM scheduled_events
                WHERE status = 'PENDING' AND run_at <= NOW()
                ORDER BY run_at ASC
                LIMIT %s
                FOR UPDATE SKIP LOCKED
                """,
                (max(1, int(limit)),),
            )
            event_ids = [r["id"] for r in cur.fetchall()]

    summary: dict[str, Any] = {
        "claimed": len(event_ids),
        "sent": 0,
        "cancelled": 0,
        "skipped": 0,
        "errors": [],
        "results": [],
    }
    for eid in event_ids:
        try:
            res = fire_scheduled_event(eid, force=False, llm_client=llm_client)
            summary["results"].append(res)
            act = res.get("action")
            if act == "sent":
                summary["sent"] += 1
            elif act == "cancelled":
                summary["cancelled"] += 1
            elif act == "skipped":
                summary["skipped"] += 1
        except Exception as exc:
            summary["errors"].append({"eventId": eid, "error": f"{type(exc).__name__}: {exc}"})
    return summary


def list_scheduled_events(
    *,
    user_id: str | None = None,
    reservation_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Query scheduled events for demo inspection and dashboards."""
    clauses: list[str] = []
    params: list[Any] = []
    if user_id:
        if not is_uuid(user_id):
            raise ValueError("Invalid user_id UUID")
        clauses.append("se.user_id = %s")
        params.append(user_id)
    if reservation_id:
        if not is_uuid(reservation_id):
            raise ValueError("Invalid reservation_id UUID")
        clauses.append("se.reservation_id = %s")
        params.append(reservation_id)
    if status:
        clauses.append("UPPER(se.status) = UPPER(%s)")
        params.append(status.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(200, int(limit))))

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT se.*, r.booking_code, r.status AS reservation_status
                FROM scheduled_events se
                LEFT JOIN reservations r ON r.id = se.reservation_id
                {where_sql}
                ORDER BY se.run_at ASC
                LIMIT %s
                """,
                params,
            )
            rows = cur.fetchall()
    return [serialize_row(r) for r in rows]
