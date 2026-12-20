"""Agent/LLM-driven proactive triggers: ABANDONED_INTENT and WINBACK_OFFER.

- ``AbandonedIntentClassifier`` uses the Gemini Decisions API
  (``gemini-decision-1``) to classify whether an idle thread represents an
  abandoned discovery conversation that deserves a single gentle nudge.
  Reuses transport and constants from ``agent.prompts.router``.
- ``scan_abandoned_threads()`` finds idle ``concierge`` threads, classifies
  them, extracts any discussed venue/slot from ``tool_context``, shifts the
  target ``run_at`` out of quiet hours (22:00-09:30 IST), and enqueues at most
  one ``ABANDONED_INTENT`` event per thread (``abandoned:{conversation_id}``).
- ``scan_winback_candidates()`` finds positive/neutral past visitors whose
  last visit was 21-30 days ago (opted into promos, no open tickets, no active
  upcoming booking) and enqueues ``WINBACK_OFFER`` (``winback:{user_id}:{date}``).
"""

from __future__ import annotations

import json
import os
import random
import time
import urllib.error
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from agent.compat import coerce_ist_iso, now_ist_datetime
from agent.prompts.router import (
    DECISIONS_ENDPOINT,
    DECISIONS_MODEL,
    TransportFn,
    _default_transport,
)
from db import get_conn
from tools.common import IST, is_uuid, serialize_row, shift_out_of_quiet_hours

DEFAULT_ABANDONED_THRESHOLD = 0.65
DEFAULT_NUDGE_THRESHOLD = 0.60

DEFAULT_WINBACK_OFFER_CONFIG: dict[str, Any] = {
    "tag": "WELCOME BACK",
    "title": "Complimentary dessert on us",
    "perk_desc": "Free Classic Tiramisu on your next dine-in visit (min bill Rs 800).",
    "valid_days": 7,
    "discount_meta": {"type": "free_item", "item_code": "DES-005", "min_bill_inr": 800},
}


@dataclass(frozen=True)
class AbandonedClassification:
    is_abandoned: bool
    thread_stage: str
    p_abandoned: float
    p_should_nudge: float
    source: str  # "decisions_api" | "fallback_default"
    signals: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    latency_ms: int = 0


def _build_abandoned_questions() -> dict[str, Any]:
    return {
        "thread_stage": {
            "type": "choice",
            "instructions": (
                "What stage was this GoodFoods Hearth restaurant chat in when "
                "the guest stopped replying?"
            ),
            "criteria": {
                "discovering": (
                    "Guest was actively browsing outlets, menus, dietary options, "
                    "or checking table availability/slots and stopped before booking "
                    "or declining."
                ),
                "booked": (
                    "Guest already confirmed or holds a reservation in this thread."
                ),
                "resolved_or_declined": (
                    "Guest clearly finished, thanked and wrapped up, cancelled, or "
                    "declined ('maybe later', 'never mind', 'we went elsewhere')."
                ),
                "support_issue": (
                    "Thread involves a complaint, refund, billing dispute, severe "
                    "allergy escalation, or open support ticket."
                ),
                "smalltalk": (
                    "Casual greeting, test ping, or off-topic chat with no dining intent."
                ),
            },
        },
        "is_abandoned_discovery": {
            "type": "noul",
            "instructions": (
                "Did the guest abandon an active restaurant discovery or table-booking "
                "intent before completing it, without saying goodbye or declining?"
            ),
            "criteria": {
                "true_description": (
                    "Guest asked about venues, dishes, or a table/slot and simply went "
                    "quiet mid-decision."
                ),
                "false_description": (
                    "Guest booked a table, declined, resolved their question, complained, "
                    "or only sent a greeting."
                ),
            },
        },
        "should_nudge": {
            "type": "noul",
            "instructions": (
                "Would sending ONE gentle, low-pressure follow-up nudge to this guest "
                "be appropriate and helpful?"
            ),
            "criteria": {
                "true_description": (
                    "Friendly, unresolved dining search where a brief reminder about "
                    "the outlet or open slot is genuinely helpful."
                ),
                "false_description": (
                    "Guest seemed frustrated, explicitly opted out or declined, already "
                    "booked, or there is a support/safety issue."
                ),
            },
        },
    }


def format_thread_transcript(messages: list[dict[str, Any]], *, max_messages: int = 8) -> str:
    """Build a compact transcript snippet for the Decisions API classifier."""
    lines: list[str] = []
    for m in messages[-max_messages:]:
        sender = str(m.get("sender") or "unknown").lower()
        role_label = "Guest" if sender == "user" else ("Bot" if sender == "agent" else "System")
        text = str(m.get("text") or "").strip()
        if not text:
            continue
        ts = coerce_ist_iso(m.get("created_at"))[:16].replace("T", " ")
        lines.append(f"[{ts} IST] {role_label}: {text[:260]}")
    return "\n".join(lines)


class AbandonedIntentClassifier:
    """Classifies whether an idle thread is abandoned using Gemini Decisions API."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        endpoint: str = DECISIONS_ENDPOINT,
        model: str = DECISIONS_MODEL,
        abandoned_threshold: float = DEFAULT_ABANDONED_THRESHOLD,
        nudge_threshold: float = DEFAULT_NUDGE_THRESHOLD,
        timeout: float = 5.0,
        transport: TransportFn | None = None,
    ):
        self.api_key = (
            api_key
            if api_key is not None
            else (
                os.environ.get("GEMINI_API_KEY")
                or os.environ.get("GOOGLE_API_KEY")
                or ""
            ).strip()
        )
        self.endpoint = endpoint
        self.model = model
        self.abandoned_threshold = abandoned_threshold
        self.nudge_threshold = nudge_threshold
        self.timeout = timeout
        self._transport = transport or _default_transport
        self._questions = _build_abandoned_questions()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _combine_answers(self, answers: dict[str, Any], latency_ms: int) -> AbandonedClassification:
        stage_ans = answers.get("thread_stage") or {}
        aband_ans = answers.get("is_abandoned_discovery") or {}
        nudge_ans = answers.get("should_nudge") or {}

        stage = str(stage_ans.get("choice") or "unknown").strip().lower()
        p_abandoned = float(aband_ans.get("noul", 0.0))
        p_nudge = float(nudge_ans.get("noul", 0.0))

        signals = {
            "thread_stage": stage,
            "stage_probabilities": stage_ans.get("probabilities") or {},
            "p_abandoned_discovery": round(p_abandoned, 4),
            "p_should_nudge": round(p_nudge, 4),
        }

        if stage != "discovering":
            return AbandonedClassification(
                is_abandoned=False,
                thread_stage=stage,
                p_abandoned=p_abandoned,
                p_should_nudge=p_nudge,
                source="decisions_api",
                signals=signals,
                reason=f"stage_not_discovering:{stage}",
                latency_ms=latency_ms,
            )

        if p_abandoned < self.abandoned_threshold:
            return AbandonedClassification(
                is_abandoned=False,
                thread_stage=stage,
                p_abandoned=p_abandoned,
                p_should_nudge=p_nudge,
                source="decisions_api",
                signals=signals,
                reason=f"p_abandoned={p_abandoned:.2f} < {self.abandoned_threshold:.2f}",
                latency_ms=latency_ms,
            )

        if p_nudge < self.nudge_threshold:
            return AbandonedClassification(
                is_abandoned=False,
                thread_stage=stage,
                p_abandoned=p_abandoned,
                p_should_nudge=p_nudge,
                source="decisions_api",
                signals=signals,
                reason=f"p_should_nudge={p_nudge:.2f} < {self.nudge_threshold:.2f}",
                latency_ms=latency_ms,
            )

        return AbandonedClassification(
            is_abandoned=True,
            thread_stage=stage,
            p_abandoned=p_abandoned,
            p_should_nudge=p_nudge,
            source="decisions_api",
            signals=signals,
            reason=f"abandoned_discovery p={p_abandoned:.2f} nudge={p_nudge:.2f}",
            latency_ms=latency_ms,
        )

    def classify(
        self,
        transcript: str,
        *,
        idle_minutes: float | None = None,
    ) -> AbandonedClassification:
        """Fail-closed classification: returns ``is_abandoned=False`` on error/missing key."""
        cleaned = (transcript or "").strip()
        if not cleaned:
            return AbandonedClassification(
                is_abandoned=False,
                thread_stage="unknown",
                p_abandoned=0.0,
                p_should_nudge=0.0,
                source="fallback_default",
                reason="empty_transcript",
            )

        if not self.configured and self._transport is _default_transport:
            return AbandonedClassification(
                is_abandoned=False,
                thread_stage="unknown",
                p_abandoned=0.0,
                p_should_nudge=0.0,
                source="fallback_default",
                reason="decisions_api_key_missing",
            )

        parts = []
        if idle_minutes is not None:
            parts.append(f"idle_minutes_since_last_turn: {int(idle_minutes)}")
        parts.append("conversation_transcript:")
        parts.append(cleaned)

        payload = {
            "model": self.model,
            "input": "\n".join(parts),
            "questions": self._questions,
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": self.api_key,
        }

        t0 = time.monotonic()
        try:
            data = self._transport(self.endpoint, payload, headers, self.timeout)
            latency_ms = int((time.monotonic() - t0) * 1000)
            answers = data.get("answers")
            if not isinstance(answers, dict):
                return AbandonedClassification(
                    is_abandoned=False,
                    thread_stage="unknown",
                    p_abandoned=0.0,
                    p_should_nudge=0.0,
                    source="fallback_default",
                    reason="missing_answers_field",
                    latency_ms=latency_ms,
                )
            return self._combine_answers(answers, latency_ms)
        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError,
            OSError,
            KeyError,
            ValueError,
        ) as exc:
            latency_ms = int((time.monotonic() - t0) * 1000)
            return AbandonedClassification(
                is_abandoned=False,
                thread_stage="unknown",
                p_abandoned=0.0,
                p_should_nudge=0.0,
                source="fallback_default",
                reason=f"classifier_error:{type(exc).__name__}",
                latency_ms=latency_ms,
            )


def _safe_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}
    return {}


def extract_discussed_slot(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Extract the most recently discussed venue/slot from persisted ``tool_context``."""
    for msg in reversed(messages):
        tool_ctx = msg.get("tool_context")
        if not isinstance(tool_ctx, list):
            continue

        call_args_by_id: dict[str, tuple[str, dict[str, Any]]] = {}
        for entry in tool_ctx:
            if not isinstance(entry, dict):
                continue
            if entry.get("role") == "assistant" and isinstance(entry.get("tool_calls"), list):
                for tc in entry["tool_calls"]:
                    if not isinstance(tc, dict):
                        continue
                    fn = tc.get("function") or {}
                    name = str(fn.get("name") or "")
                    args = _safe_json_dict(fn.get("arguments"))
                    tc_id = str(tc.get("id") or "")
                    if tc_id and name:
                        call_args_by_id[tc_id] = (name, args)

        for entry in reversed(tool_ctx):
            if not isinstance(entry, dict) or entry.get("role") != "tool":
                continue
            tname = str(entry.get("name") or "")
            tc_id = str(entry.get("tool_call_id") or "")
            args: dict[str, Any] = {}
            if tc_id in call_args_by_id:
                mapped_name, args = call_args_by_id[tc_id]
                if not tname:
                    tname = mapped_name

            raw = _safe_json_dict(entry.get("content"))
            data = raw.get("data") if isinstance(raw.get("data"), dict) else raw

            if tname in ("check_availability", "hold_table"):
                venue_ref = (
                    data.get("venue_slug")
                    or data.get("venue_id")
                    or args.get("venue_id_or_slug")
                    or args.get("venue")
                )
                booking_date = data.get("booking_date") or args.get("booking_date")
                slot = data.get("slot") or args.get("slot")
                party_size = data.get("party_size") or args.get("party_size")
                venue_name = data.get("venue_name") or data.get("venue")
                if venue_ref and booking_date and slot and party_size:
                    return {
                        "venue_slug": str(venue_ref),
                        "venue_name": str(venue_name) if venue_name else str(venue_ref),
                        "booking_date": str(booking_date),
                        "slot": str(slot),
                        "party_size": int(party_size),
                    }
            if tname == "search_restaurants":
                venues = data.get("venues") if isinstance(data.get("venues"), list) else []
                if venues and isinstance(venues[0], dict):
                    v0 = venues[0]
                    if v0.get("slug") or v0.get("name"):
                        return {
                            "venue_slug": str(v0.get("slug") or ""),
                            "venue_name": str(v0.get("name") or v0.get("slug") or ""),
                        }
    return None


def scan_abandoned_threads(
    *,
    conversation_id: str | None = None,
    min_idle_minutes: int = 120,
    lookback_hours: int = 72,
    force_due: bool = False,
    limit: int = 20,
    classifier: AbandonedIntentClassifier | None = None,
) -> dict[str, Any]:
    """Scan idle concierge threads, classify via Decisions API, and enqueue ABANDONED_INTENT."""
    if conversation_id and not is_uuid(conversation_id):
        raise ValueError("Invalid conversation_id UUID.")

    clf = classifier or AbandonedIntentClassifier()
    now_dt = now_ist_datetime()

    clauses = [
        "c.mode = 'concierge'",
        "u.promo_opt_in = TRUE",
        """NOT EXISTS (
            SELECT 1 FROM scheduled_events se
            WHERE se.idempotency_key = 'abandoned:' || c.id::text
        )""",
        """NOT EXISTS (
            SELECT 1 FROM support_tickets t
            WHERE t.user_id = c.user_id AND t.status IN ('OPEN', 'ESCALATED')
        )""",
    ]
    params: list[Any] = []
    if conversation_id:
        clauses.append("c.id = %s")
        params.append(conversation_id)
    else:
        clauses.append(
            "c.last_updated_at <= %s AND c.last_updated_at >= %s"
        )
        params.append(now_dt - timedelta(minutes=max(0, int(min_idle_minutes))))
        params.append(now_dt - timedelta(hours=max(1, int(lookback_hours))))

    where_sql = " AND ".join(clauses)
    params.append(max(1, min(100, int(limit))))

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT c.id::text AS id, c.user_id::text AS user_id, c.title,
                       c.last_updated_at, c.created_at, u.name AS guest_name
                FROM conversations c
                JOIN users u ON u.id = c.user_id
                WHERE {where_sql}
                ORDER BY c.last_updated_at DESC
                LIMIT %s
                """,
                params,
            )
            candidates = cur.fetchall()

    summary: dict[str, Any] = {
        "scanned": len(candidates),
        "classified_abandoned": 0,
        "enqueued": 0,
        "skipped": 0,
        "results": [],
    }

    for conv in candidates:
        cid = conv["id"]
        uid = conv["user_id"]

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id::text AS id, sender, text, tool_context, created_at
                    FROM messages
                    WHERE conversation_id = %s
                    ORDER BY created_at ASC, id ASC
                    """,
                    (cid,),
                )
                msgs = cur.fetchall()

                if not msgs:
                    summary["skipped"] += 1
                    summary["results"].append({"conversationId": cid, "action": "skipped", "reason": "empty_thread"})
                    continue

                first_msg_at = msgs[0]["created_at"]
                last_msg_at = msgs[-1]["created_at"]
                idle_min = max(0.0, (now_dt - last_msg_at.astimezone(IST)).total_seconds() / 60.0)

                if not conversation_id and idle_min < min_idle_minutes:
                    summary["skipped"] += 1
                    summary["results"].append({"conversationId": cid, "action": "skipped", "reason": "not_idle_enough"})
                    continue

                cur.execute(
                    """
                    SELECT 1 FROM reservations
                    WHERE user_id = %s
                      AND status IN ('HELD', 'CONFIRMED', 'MODIFIED', 'SEATED', 'COMPLETED')
                      AND created_at >= %s
                    LIMIT 1
                    """,
                    (uid, first_msg_at),
                )
                if cur.fetchone():
                    summary["skipped"] += 1
                    summary["results"].append({"conversationId": cid, "action": "skipped", "reason": "user_already_booked"})
                    continue

        transcript = format_thread_transcript(msgs)
        verdict = clf.classify(transcript, idle_minutes=idle_min)

        if not verdict.is_abandoned:
            summary["skipped"] += 1
            summary["results"].append(
                {
                    "conversationId": cid,
                    "action": "not_abandoned",
                    "reason": verdict.reason,
                    "stage": verdict.thread_stage,
                    "source": verdict.source,
                    "signals": verdict.signals,
                }
            )
            continue

        summary["classified_abandoned"] += 1
        slot_info = extract_discussed_slot(msgs) or {}

        # Schedule at last_msg_at + deterministic 2-4 hr offset, shifted out of quiet hours.
        rng = random.Random(f"abandoned:{cid}")
        offset_min = rng.randint(120, 240)
        if force_due:
            run_at = now_dt
            shifted = False
        else:
            raw_run_at = last_msg_at.astimezone(IST) + timedelta(minutes=offset_min)
            run_at, shifted = shift_out_of_quiet_hours(raw_run_at)

        idem_key = f"abandoned:{cid}"
        payload = {
            "conversation_id": cid,
            "last_msg_at": coerce_ist_iso(last_msg_at),
            "idle_minutes": round(idle_min, 1),
            "offset_minutes": offset_min,
            "shifted_for_quiet_hours": shifted,
            "classification_source": verdict.source,
            "thread_stage": verdict.thread_stage,
            "p_abandoned": round(verdict.p_abandoned, 4),
            "p_should_nudge": round(verdict.p_should_nudge, 4),
            **slot_info,
        }

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO scheduled_events (
                        user_id, reservation_id, event_type, idempotency_key, run_at, status, payload
                    )
                    VALUES (%s, NULL, 'ABANDONED_INTENT', %s, %s, 'PENDING', %s::jsonb)
                    ON CONFLICT (idempotency_key) DO NOTHING
                    RETURNING *
                    """,
                    (uid, idem_key, run_at, json.dumps(payload)),
                )
                inserted = cur.fetchone()

        if inserted:
            summary["enqueued"] += 1
            summary["results"].append(
                {
                    "conversationId": cid,
                    "action": "enqueued",
                    "event": serialize_row(inserted),
                    "classification": verdict.signals,
                }
            )
        else:
            summary["skipped"] += 1
            summary["results"].append(
                {
                    "conversationId": cid,
                    "action": "duplicate",
                    "reason": "already_nudged_or_queued",
                }
            )

    return summary


def scan_winback_candidates(
    *,
    user_id: str | None = None,
    min_days: int = 21,
    max_days: int = 30,
    force_due: bool = False,
    limit: int = 20,
    offer_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Find positive/neutral past visitors (21-30d ago) and enqueue WINBACK_OFFER."""
    if user_id and not is_uuid(user_id):
        raise ValueError("Invalid user_id UUID.")

    now_dt = now_ist_datetime()
    effective_offer = dict(offer_config or DEFAULT_WINBACK_OFFER_CONFIG)

    user_filter = "AND u.id = %s" if user_id else ""
    params: list[Any] = []
    if user_id:
        params.append(user_id)
    params.extend([max(0, int(min_days)), max(int(min_days), int(max_days)), max(1, min(100, int(limit)))])

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                WITH last_visit AS (
                    SELECT
                        r.user_id,
                        MAX(COALESCE(rc.paid_at, r.updated_at)) AS last_visit_at,
                        (ARRAY_AGG(v.name ORDER BY COALESCE(rc.paid_at, r.updated_at) DESC))[1] AS last_venue,
                        (ARRAY_AGG(v.slug ORDER BY COALESCE(rc.paid_at, r.updated_at) DESC))[1] AS last_venue_slug
                    FROM reservations r
                    JOIN venues v ON v.id = r.venue_id
                    LEFT JOIN receipts rc ON rc.reservation_id = r.id
                    WHERE r.status IN ('SEATED', 'COMPLETED')
                    GROUP BY r.user_id
                ),
                latest_fb AS (
                    SELECT DISTINCT ON (user_id)
                        user_id, rating, sentiment, created_at
                    FROM feedback
                    ORDER BY user_id, created_at DESC
                )
                SELECT
                    u.id::text AS user_id,
                    u.name AS guest_name,
                    u.promo_opt_in,
                    lv.last_visit_at,
                    lv.last_venue,
                    lv.last_venue_slug,
                    lf.rating AS last_rating,
                    lf.sentiment AS last_sentiment
                FROM users u
                JOIN last_visit lv ON lv.user_id = u.id
                LEFT JOIN latest_fb lf ON lf.user_id = u.id
                WHERE u.promo_opt_in = TRUE
                  {user_filter}
                  AND lv.last_visit_at <= NOW() - make_interval(days => %s)
                  AND lv.last_visit_at >= NOW() - make_interval(days => %s)
                  AND (lf.sentiment IS NULL OR (lf.sentiment IN ('positive', 'neutral') AND lf.rating >= 4))
                  AND NOT EXISTS (
                      SELECT 1 FROM support_tickets t
                      WHERE t.user_id = u.id AND t.status IN ('OPEN', 'ESCALATED')
                  )
                  AND NOT EXISTS (
                      SELECT 1 FROM reservations ar
                      WHERE ar.user_id = u.id AND ar.status IN ('HELD', 'CONFIRMED', 'MODIFIED')
                  )
                ORDER BY lv.last_visit_at ASC
                LIMIT %s
                """,
                params,
            )
            candidates = cur.fetchall()

    summary: dict[str, Any] = {
        "scanned": len(candidates),
        "enqueued": 0,
        "skipped": 0,
        "results": [],
    }

    for row in candidates:
        uid = row["user_id"]
        visit_dt = row["last_visit_at"].astimezone(IST)
        visit_date = visit_dt.date().isoformat()
        days_since = max(0, (now_dt.date() - visit_dt.date()).days)
        idem_key = f"winback:{uid}:{visit_date}"

        if force_due:
            run_at = now_dt
            shifted = False
        else:
            rng = random.Random(f"winback:{uid}:{visit_date}")
            jitter_min = rng.randint(0, 120)
            run_at, shifted = shift_out_of_quiet_hours(now_dt + timedelta(minutes=jitter_min))

        payload = {
            "last_visit_date": visit_date,
            "last_venue": row["last_venue"],
            "last_venue_slug": row["last_venue_slug"],
            "days_since_visit": days_since,
            "last_sentiment": row.get("last_sentiment") or "neutral",
            "last_rating": int(row["last_rating"]) if row.get("last_rating") is not None else None,
            "shifted_for_quiet_hours": shifted,
            "offer_config": effective_offer,
        }

        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO scheduled_events (
                        user_id, reservation_id, event_type, idempotency_key, run_at, status, payload
                    )
                    VALUES (%s, NULL, 'WINBACK_OFFER', %s, %s, 'PENDING', %s::jsonb)
                    ON CONFLICT (idempotency_key) DO NOTHING
                    RETURNING *
                    """,
                    (uid, idem_key, run_at, json.dumps(payload)),
                )
                inserted = cur.fetchone()

        if inserted:
            summary["enqueued"] += 1
            summary["results"].append({"userId": uid, "action": "enqueued", "event": serialize_row(inserted)})
        else:
            summary["skipped"] += 1
            summary["results"].append({"userId": uid, "action": "duplicate", "reason": "already_queued_for_visit"})

    return summary
