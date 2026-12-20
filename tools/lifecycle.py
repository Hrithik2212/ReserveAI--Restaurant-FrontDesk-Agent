"""Lifecycle MCP tools: feedback, Google review deep-link, offers, and quiet-hour-safe followups."""

from __future__ import annotations

import json
import random
import string
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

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
    shift_out_of_quiet_hours,
)

PROMO_EVENT_TYPES = {"NEW_MENU_LAUNCH", "WINBACK_OFFER", "ABANDONED_INTENT"}


def record_feedback(
    user_id: str,
    venue_id_or_slug: str,
    rating: int,
    sentiment: str,
    comment: str = "",
    reservation_id: str | None = None,
    receipt_id: str | None = None,
) -> dict[str, Any]:
    if not (1 <= rating <= 5):
        return err_response("rating must be between 1 and 5")
    sent = sentiment.lower().strip()
    if sent not in ("positive", "neutral", "negative"):
        return err_response("sentiment must be positive, neutral, or negative")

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

            cur.execute(
                """
                INSERT INTO feedback (user_id, reservation_id, receipt_id, venue_id, rating, sentiment, comment)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (user["id"], res_uuid, receipt_id, venue["id"], rating, sent, comment.strip()),
            )
            fb = serialize_row(cur.fetchone())

    suppress_review = (rating <= 3) or (sent == "negative")
    return ok_response(
        {
            "feedback": fb,
            "suppress_review_prompt": suppress_review,
            "recommend_support_mode": suppress_review,
        },
        thought_note=f"Logged {rating}/5 ({sent}) feedback for {venue['name']}"
        + (" — review prompt suppressed." if suppress_review else "."),
    )


def generate_review_link(
    venue_id_or_slug: str,
    draft_snippet: str,
    user_id: str | None = None,
    feedback_id: str | None = None,
) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            venue = resolve_venue(cur, venue_id_or_slug)
            if not venue:
                return err_response(f"Unknown venue: {venue_id_or_slug}")

            if feedback_id:
                cur.execute("SELECT rating, sentiment FROM feedback WHERE id = %s", (feedback_id,))
                fb = cur.fetchone()
                if fb and (fb["rating"] <= 3 or fb["sentiment"] == "negative"):
                    return err_response(
                        "Cannot generate Google Maps review link for negative/low-rating feedback; switch to Support Mode."
                    )
                cur.execute("UPDATE feedback SET draft_snippet = %s WHERE id = %s", (draft_snippet.strip(), feedback_id))
            elif user_id:
                u = resolve_user(cur, user_id)
                if u:
                    cur.execute(
                        """
                        SELECT rating, sentiment FROM feedback
                        WHERE user_id = %s AND venue_id = %s
                        ORDER BY created_at DESC LIMIT 1
                        """,
                        (u["id"], venue["id"]),
                    )
                    latest = cur.fetchone()
                    if latest and (latest["rating"] <= 3 or latest["sentiment"] == "negative"):
                        return err_response(
                            "Latest guest feedback at this venue is negative; withholding Google Maps review link."
                        )

    maps_url = f"https://search.google.com/local/writereview?placeid={quote_plus(venue['google_place_id'])}"
    card = {
        "type": "google_review",
        "outlet": venue["name"],
        "ratingPreview": 5,
        "draftSnippet": draft_snippet.strip(),
        "ctaLabel": "Share Google review",
        "mapsUrl": maps_url,
    }
    return ok_response(
        {"venue_name": venue["name"], "place_id": venue["google_place_id"], "maps_url": maps_url, "draft_snippet": draft_snippet.strip()},
        thought_note=f"Prepared Google Maps review link + copyable draft for {venue['name']}.",
        card_hint=card,
    )


def issue_offer(
    user_id: str,
    tag: str,
    title: str,
    perk_desc: str,
    valid_days: int = 7,
    discount_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
            code = f"EMBER-{suffix}"
            expires_at = (now_ist() + timedelta(days=max(1, valid_days))).replace(hour=23, minute=59, second=0, microsecond=0)
            cur.execute(
                """
                INSERT INTO offers (user_id, code, tag, title, perk_desc, discount_meta, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                RETURNING *
                """,
                (user["id"], code, tag.strip(), title.strip(), perk_desc.strip(), json.dumps(discount_meta or {}), expires_at),
            )
            offer = serialize_row(cur.fetchone())

    card = {
        "type": "offer_card",
        "tag": tag.strip(),
        "title": title.strip(),
        "description": perk_desc.strip(),
        "validity": f"Valid till {expires_at.strftime('%d %b')}",
        "code": code,
    }
    return ok_response(
        {"offer": offer},
        thought_note=f"Issued single-use perk {code} valid for {valid_days} day(s).",
        card_hint=card,
    )


def schedule_followup(
    user_id: str,
    event_type: str,
    run_at_iso: str,
    idempotency_key: str,
    reservation_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        raw_dt = datetime.fromisoformat(run_at_iso.replace("Z", "+00:00"))
    except ValueError:
        return err_response(f"Invalid run_at_iso '{run_at_iso}'. Expected ISO-8601 timestamp.")

    ev_type = event_type.upper().strip()
    effective_dt = raw_dt.astimezone(IST) if raw_dt.tzinfo else raw_dt.replace(tzinfo=IST)
    shifted = False
    if ev_type in PROMO_EVENT_TYPES:
        effective_dt, shifted = shift_out_of_quiet_hours(effective_dt)

    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            if ev_type in PROMO_EVENT_TYPES and not user["promo_opt_in"]:
                return err_response("Guest has opted out of promotional follow-ups.")

            # Enforce 1 promo/week cap on marketing campaigns.
            if ev_type == "NEW_MENU_LAUNCH":
                cur.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM scheduled_events
                    WHERE user_id = %s AND event_type = 'NEW_MENU_LAUNCH'
                      AND status IN ('PENDING', 'SENT')
                      AND run_at >= %s - INTERVAL '7 days'
                      AND run_at <= %s + INTERVAL '7 days'
                    """,
                    (user["id"], effective_dt, effective_dt),
                )
                if cur.fetchone()["cnt"] >= 1:
                    return err_response("Weekly promo cap reached (max 1 menu launch nudge per 7 days).")

            res_uuid = None
            if reservation_id:
                res = resolve_booking(cur, reservation_id)
                res_uuid = str(res["id"]) if res else None

            cur.execute(
                """
                INSERT INTO scheduled_events (user_id, reservation_id, event_type, idempotency_key, run_at, status, payload)
                VALUES (%s, %s, %s, %s, %s, 'PENDING', %s::jsonb)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING *
                """,
                (user["id"], res_uuid, ev_type, idempotency_key.strip(), effective_dt, json.dumps(payload or {})),
            )
            inserted = cur.fetchone()
            if inserted is None:
                cur.execute("SELECT * FROM scheduled_events WHERE idempotency_key = %s", (idempotency_key.strip(),))
                existing = serialize_row(cur.fetchone())
                return ok_response(
                    {"scheduled": False, "duplicate": True, "shifted_for_quiet_hours": shifted, "event": existing},
                    thought_note=f"Duplicate idempotency_key '{idempotency_key}'; skipped re-enqueue.",
                )

    ev = serialize_row(inserted)
    return ok_response(
        {"scheduled": True, "duplicate": False, "shifted_for_quiet_hours": shifted, "event": ev},
        thought_note=f"Scheduled {ev_type} for {ev['run_at']}" + (" (shifted out of quiet hours)." if shifted else "."),
    )
