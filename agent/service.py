"""End-to-end user-driven (USER_MESSAGE) turn service for GoodFoods Hearth.

Wires together:
- PostgreSQL persistence (``users``, ``peer_cards``, ``conversations``, ``messages``,
  ``reservations``, ``support_tickets``, ``receipts``, ``message_reactions``)
- Dual-mode policy orchestrator (``agent.prompts.PolicyOrchestrator`` + ``ModeRouter``)
- V1 MCP tool registry (``tools.registry.dispatch_tool`` + ``tools.reactions``)
- Multi-provider LLM client (``agent.llm.APIClient`` + ``agent.compat``)

Out of scope for this service:
- System-scheduled triggers (``PRE_ARRIVAL_REMINDER``, ``POST_VISIT_FEEDBACK``, ``NEW_MENU_LAUNCH``)
- Agent/LLM-driven proactive triggers (``ABANDONED_INTENT``, ``WINBACK``)
"""

from __future__ import annotations

import copy
import json
import os
import re
import uuid
from datetime import datetime
from typing import Any

from agent.compat import (
    coerce_ist_iso,
    now_ist_datetime,
    strip_interrupted_and_dangling_tool_tails,
)
from agent.llm import APIClient, FallbackLLMClient, get_client
from agent.prompts.context import (
    PeerCardContext,
    SessionStateContext,
    TurnEnvelope,
)
from agent.prompts.orchestrator import PolicyOrchestrator, TurnResult
from agent.prompts.policy import AgentMode, Channel, TriggerType, validate_mode
from db import get_conn
from providers import detect_provider, list_providers
from tools.common import is_uuid, serialize_row
from tools.reactions import react_to_message
from tools.registry import dispatch_tool
from tools.schemas import TOOL_INPUT_MODELS, TOOL_SCHEMAS

# Excluded from the user-driven LLM toolset:
# - react_to_message: PolicyOrchestrator exposes `react_with_emoji` and routes via reaction_sink.
# - schedule_followup: proactive scheduling is out of scope for USER_MESSAGE flow.
EXCLUDED_USER_DRIVEN_TOOLS: frozenset[str] = frozenset(
    {
        "react_to_message",
        "schedule_followup",
    }
)

# Maps PolicyOrchestrator reaction keys -> tools/reactions.py keys.
_REACTION_KEY_MAP: dict[str, str] = {
    "love": "love",
    "ack": "like",
    "hype": "fire",
}

# Curated tool-calling-capable models shown in the frontend switcher per provider.
_CURATED_PROVIDER_MODELS: dict[str, tuple[str, ...]] = {
    "vaaya": (
        "google/gemma-4-26b-a4b-it:free",
        "google/gemma-4-26b-a4b-it",
        "vaaya/free",
        "deepseek/deepseek-v4-flash:free",
        "openai/gpt-oss-120b:free",
    ),
    "gemini": (
        "gemma-4-26b-a4b-it",
        "gemma-4-31b-it",
        "gemini-helium",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
    ),
    "openrouter": (
        "google/gemma-4-26b-a4b-it",
        "google/gemma-4-26b-a4b-it:free",
        "meta-llama/llama-3.1-8b-instruct",
        "qwen/qwen3-plus",
        "deepseek/deepseek-chat",
        "anthropic/claude-sonnet-4.6",
        "openai/gpt-4o-mini",
    ),
    "openai-compatible": (
        "llama-3.1-8b-instant",
        "llama-3.3-70b-versatile",
    ),
}

# Ordered default primary + fallback chain for USER_MESSAGE turns.
# Vaaya (26B A4B free) -> Gemini (26B A4B) -> OpenRouter (26B A4B) -> Gemini (31B).
DEFAULT_FALLBACK_CHAIN: tuple[tuple[str, str], ...] = (
    ("vaaya", "google/gemma-4-26b-a4b-it:free"),
    ("gemini", "gemma-4-26b-a4b-it"),
    ("openrouter", "google/gemma-4-26b-a4b-it"),
    ("gemini", "gemma-4-31b-it"),
)

_PROVIDER_DISPLAY_ORDER: tuple[str, ...] = ("vaaya", "gemini", "openrouter", "openai-compatible")

# Seeded quick-pick guest handles shown on LoginPage (demo convenience).
DEMO_GUEST_PRESETS: tuple[dict[str, str], ...] = (
    {"name": "Aarav", "phone": "+919845011111", "note": "Indiranagar · 650 pts"},
    {"name": "Divya", "phone": "+919845066666", "note": "Support demo · 140 pts"},
    {"name": "Vikram", "phone": "+919845055555", "note": "Formal tone · 920 pts"},
)


# ---------------------------------------------------------------------------
# 1. Phone / Auth & Provider Model Discovery
# ---------------------------------------------------------------------------

def normalize_phone_e164(raw_phone: str) -> str:
    """Normalize a 10-digit Indian mobile or ``+91...`` string to ``+91XXXXXXXXXX``."""
    digits = re.sub(r"\D", "", str(raw_phone or ""))
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    if raw_phone.strip().startswith("+") and len(digits) >= 8:
        return f"+{digits}"
    if len(digits) >= 8:
        return f"+91{digits[-10:]}"
    raise ValueError("Please provide a valid phone number (at least 10 digits).")


def sanitize_guest_name(raw_name: str | None) -> str:
    """Trim, collapse whitespace, and cap a guest display name at 60 characters."""
    cleaned = re.sub(r"\s+", " ", str(raw_name or "")).strip()
    if len(cleaned) > 60:
        cleaned = cleaned[:60].strip()
    return cleaned


def _serialize_user_record(user: dict[str, Any], peer_card: dict[str, Any]) -> dict[str, Any]:
    return {
        "userId": str(user["id"]),
        "phone": user["phone_or_handle"],
        "name": user["name"],
        "embersPoints": int(user.get("embers_points") or 0),
        "homeCity": peer_card.get("home_city") or "Bengaluru",
        "emojiAffinity": float(
            peer_card.get("emoji_affinity") if peer_card.get("emoji_affinity") is not None else 0.35
        ),
    }


def find_user_by_phone(phone: str) -> dict[str, Any] | None:
    """Look up an existing guest by phone number without creating a row."""
    handle = normalize_phone_e164(phone)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE phone_or_handle = %s", (handle,))
            user = cur.fetchone()
            if not user:
                return None
            cur.execute("SELECT * FROM peer_cards WHERE user_id = %s", (user["id"],))
            peer_card = cur.fetchone() or {}
    return _serialize_user_record(user, peer_card)


def login_or_create_user(phone: str, name: str | None = None, *, channel: str = "web") -> dict[str, Any]:
    """Resolve a guest by phone number, creating a default ``users`` + ``peer_cards`` row if new.

    Existing users are never renamed on subsequent sign-ins.
    """
    handle = normalize_phone_e164(phone)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE phone_or_handle = %s", (handle,))
            user = cur.fetchone()
            if not user:
                guest_name = sanitize_guest_name(name) or f"Guest {handle[-4:]}"
                cur.execute(
                    """
                    INSERT INTO users (phone_or_handle, channel, name, embers_points, promo_opt_in, preferred_language)
                    VALUES (%s, %s, %s, 0, TRUE, 'en')
                    RETURNING *
                    """,
                    (handle, channel, guest_name),
                )
                user = cur.fetchone()
            cur.execute("SELECT * FROM peer_cards WHERE user_id = %s", (user["id"],))
            peer_card = cur.fetchone()
            if not peer_card:
                cur.execute(
                    """
                    INSERT INTO peer_cards (user_id, home_city, emoji_affinity)
                    VALUES (%s, 'Bengaluru', 0.35)
                    RETURNING *
                    """,
                    (user["id"],),
                )
                peer_card = cur.fetchone()

    return _serialize_user_record(user, peer_card)


def list_available_models() -> dict[str, Any]:
    """Return configured LLM providers and selectable models for mid-conversation switching."""
    default_profile = detect_provider()
    env_model = (os.environ.get("LLM_MODEL") or "").strip()
    default_provider = default_profile.name if default_profile else "mock"
    default_model = env_model or (default_profile.default_model if default_profile else "offline-mock")

    # Prefer configured Vaaya primary -> Gemini -> OpenRouter display ordering.
    registered = {p.name: p for p in list_providers()}
    ordered_profiles = [registered[n] for n in _PROVIDER_DISPLAY_ORDER if n in registered]
    for p in registered.values():
        if p.name not in _PROVIDER_DISPLAY_ORDER:
            ordered_profiles.append(p)

    groups: list[dict[str, Any]] = []
    for profile in ordered_profiles:
        if not profile.resolve_api_key():
            continue
        curated = list(_CURATED_PROVIDER_MODELS.get(profile.name, profile.fallback_models))
        if profile.name == default_provider and default_model and default_model not in curated:
            curated.insert(0, default_model)
        groups.append(
            {
                "provider": profile.name,
                "displayName": profile.display_name or profile.name,
                "defaultModel": (
                    default_model
                    if profile.name == default_provider and default_model
                    else profile.default_model
                ),
                "models": [
                    {
                        "provider": profile.name,
                        "model": m,
                        "label": m.split("/", 1)[-1] if "/" in m else m,
                    }
                    for m in curated
                ],
            }
        )

    return {
        "defaultProvider": default_provider if any(g["provider"] == default_provider for g in groups) else (groups[0]["provider"] if groups else "mock"),
        "defaultModel": default_model if any(g["provider"] == default_provider for g in groups) else (groups[0]["defaultModel"] if groups else "offline-mock"),
        "providers": groups,
        "hasLiveProvider": bool(groups),
        "fallbackChain": [
            {"provider": p, "model": m}
            for p, m in DEFAULT_FALLBACK_CHAIN
            if any(g["provider"] == p for g in groups)
        ],
    }


def resolve_llm_client(
    *,
    provider: str | None = None,
    model: str | None = None,
    session_id: str | None = None,
) -> Any:
    """Build a ``FallbackLLMClient`` ordered primary -> configured fallbacks (Vaaya -> Gemini -> OpenRouter)."""
    candidates: list[APIClient] = []
    seen: set[tuple[str, str]] = set()

    def _try_add(pname: str | None, mname: str | None) -> None:
        try:
            c = APIClient(provider=pname or None, model=mname or None, session_id=session_id)
        except Exception:
            return
        if not c.available:
            return
        key = (c.provider_name, c.model)
        if key not in seen:
            seen.add(key)
            candidates.append(c)

    if provider or model:
        _try_add(provider, model)

    for fb_provider, fb_model in DEFAULT_FALLBACK_CHAIN:
        _try_add(fb_provider, fb_model)

    if not candidates:
        return get_client(session_id=session_id)
    if len(candidates) == 1:
        return candidates[0]
    return FallbackLLMClient(candidates)


# ---------------------------------------------------------------------------
# 2. Toolset & Executor Adapters
# ---------------------------------------------------------------------------

def _strip_injected_field(schema: dict[str, Any], field_name: str) -> dict[str, Any]:
    """Return a copy of a tool schema with a server-injected field removed."""
    sc = copy.deepcopy(schema)
    params = (sc.get("function") or {}).get("parameters")
    if not isinstance(params, dict):
        return sc
    props = params.get("properties")
    if isinstance(props, dict) and field_name in props:
        props.pop(field_name, None)
    req = params.get("required")
    if isinstance(req, list) and field_name in req:
        params["required"] = [r for r in req if r != field_name]
    return sc


def build_user_driven_tool_schemas() -> list[dict[str, Any]]:
    """Build LLM-exposed V1 MCP schemas for the USER_MESSAGE flow.

    Excludes ``react_to_message`` (replaced by PolicyOrchestrator's
    ``react_with_emoji``) and ``schedule_followup`` (out of scope), and strips
    server-injected ``user_id`` / ``source_msg_id`` fields so the LLM never
    guesses or hallucinates UUIDs.
    """
    out: list[dict[str, Any]] = []
    for schema in TOOL_SCHEMAS:
        name = (schema.get("function") or {}).get("name") or ""
        if not name or name in EXCLUDED_USER_DRIVEN_TOOLS:
            continue
        cleaned = _strip_injected_field(schema, "user_id")
        if name == "save_memory":
            cleaned = _strip_injected_field(cleaned, "source_msg_id")
        out.append(cleaned)
    return out


def make_db_tool_executor(user_id: str, user_msg_id: str):
    """Create a tool executor callback bound to the authenticated guest & message."""

    def _exec(name: str, args: dict[str, Any]) -> dict[str, Any]:
        payload = dict(args or {})
        model = TOOL_INPUT_MODELS.get(name)
        if model is not None:
            fields = model.model_fields
            if "user_id" in fields:
                payload["user_id"] = user_id
            if name == "save_memory" and "source_msg_id" in fields and not payload.get("source_msg_id"):
                payload["source_msg_id"] = user_msg_id
        return dispatch_tool(name, payload)

    return _exec


def make_reaction_sink(user_msg_id: str, channel: Channel):
    """Bridge PolicyOrchestrator's Step 1 ``react_with_emoji`` into Postgres ``message_reactions``."""

    def _sink(reaction_key: str, emoji: str, reason: str) -> None:
        chosen = (emoji or "").strip() or _REACTION_KEY_MAP.get(reaction_key, "like")
        react_to_message(
            message_id=user_msg_id,
            reaction=chosen,
            action="set",
            actor="agent",
            channel=channel,
            reason=reason,
        )

    return _sink


# ---------------------------------------------------------------------------
# 3. DB Context & History Hydration
# ---------------------------------------------------------------------------

def _as_list(val: Any) -> list[Any]:
    return list(val) if isinstance(val, list) else []


def _load_guest_contexts(cur, user_id: str) -> tuple[PeerCardContext, SessionStateContext]:
    cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
    user = cur.fetchone()
    if not user:
        raise ValueError(f"Unknown user_id: {user_id}")

    cur.execute("SELECT * FROM peer_cards WHERE user_id = %s", (user_id,))
    pc = cur.fetchone() or {}

    peer_card = PeerCardContext(
        name=str(user.get("name") or "Guest"),
        home_city=str(pc.get("home_city") or "Bengaluru"),
        preferred_areas=_as_list(pc.get("preferred_areas")),
        dietary_summary=_as_list(pc.get("dietary_summary")),
        companions_diet=_as_list(pc.get("companions_diet")),
        favorite_dishes=_as_list(pc.get("favorite_dishes")),
        embers_points=int(user.get("embers_points") or 0),
        emoji_affinity=float(pc.get("emoji_affinity") if pc.get("emoji_affinity") is not None else 0.35),
        rolling_summary=str(pc.get("rolling_summary") or ""),
    )

    cur.execute(
        """
        SELECT r.booking_code, v.name AS venue, v.slug AS venue_slug, r.booking_date, r.slot,
               r.party_size, r.status, r.dietary_note, r.occasion_note
        FROM reservations r
        JOIN venues v ON v.id = r.venue_id
        WHERE r.user_id = %s AND r.status IN ('HELD', 'CONFIRMED', 'MODIFIED')
        ORDER BY r.booking_date ASC, r.slot ASC
        LIMIT 5
        """,
        (user_id,),
    )
    active_reservations = [serialize_row(r) for r in cur.fetchall()]

    cur.execute(
        """
        SELECT t.ticket_code, v.name AS venue, t.category, t.severity, t.status, t.summary, t.sla_minutes
        FROM support_tickets t
        JOIN venues v ON v.id = t.venue_id
        WHERE t.user_id = %s AND t.status IN ('OPEN', 'ESCALATED')
        ORDER BY t.created_at DESC
        LIMIT 5
        """,
        (user_id,),
    )
    open_tickets = [serialize_row(t) for t in cur.fetchall()]

    cur.execute(
        """
        SELECT rc.receipt_code, v.name AS venue, rc.total_inr, rc.paid_at
        FROM receipts rc
        JOIN venues v ON v.id = rc.venue_id
        WHERE rc.user_id = %s
        ORDER BY rc.paid_at DESC
        LIMIT 1
        """,
        (user_id,),
    )
    receipt_row = cur.fetchone()
    last_receipt = serialize_row(receipt_row) if receipt_row else None

    session_state = SessionStateContext(
        active_reservations=active_reservations,
        open_tickets=open_tickets,
        last_receipt=last_receipt,
    )
    return peer_card, session_state


def _reconstruct_llm_history(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rebuild canonical timestamped OpenAI-shape history from persisted ``messages`` rows."""
    history: list[dict[str, Any]] = []
    for row in rows:
        sender = row.get("sender")
        ts_iso = coerce_ist_iso(row.get("created_at"))
        text = str(row.get("text") or "").strip()

        if sender == "user":
            if text:
                history.append({"role": "user", "content": text, "timestamp": ts_iso})
            continue

        if sender == "agent":
            tool_ctx = row.get("tool_context")
            if isinstance(tool_ctx, list) and tool_ctx:
                for tm in tool_ctx:
                    if isinstance(tm, dict) and tm.get("role") in ("assistant", "tool"):
                        entry = dict(tm)
                        entry.setdefault("timestamp", ts_iso)
                        history.append(entry)
            if text:
                history.append({"role": "assistant", "content": text, "timestamp": ts_iso})

    return strip_interrupted_and_dangling_tool_tails(history)


# ---------------------------------------------------------------------------
# 4. Conversation CRUD & Frontend Serialization
# ---------------------------------------------------------------------------

def _serialize_thought(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or not raw.get("label"):
        return None
    return raw


def _group_rows_to_turns(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert flat ``messages`` rows into frontend ``ChatTurn[]`` with exact IST timestamps."""
    turns: list[dict[str, Any]] = []
    for row in rows:
        sender = row.get("sender") or "agent"
        mode = validate_mode(row.get("mode"))
        created_at = coerce_ist_iso(row.get("created_at"))
        bubble: dict[str, Any] = {
            "id": str(row["id"]),
            "createdAt": created_at,
        }
        if row.get("text"):
            bubble["text"] = row["text"]
        if row.get("receipt_status"):
            bubble["receipt"] = row["receipt_status"]
        if row.get("tapback"):
            bubble["tapback"] = row["tapback"]
        if isinstance(row.get("card_payload"), dict):
            bubble["card"] = row["card_payload"]

        thought = _serialize_thought(row.get("thought_trace"))
        model_id = row.get("model_id") or None
        provider = row.get("provider") or None

        # Group consecutive agent bubbles belonging to the same turn (no user msg in between).
        if (
            turns
            and sender == "agent"
            and turns[-1]["sender"] == "agent"
            and turns[-1].get("mode") == mode
            and thought is None
        ):
            turns[-1]["bubbles"].append(bubble)
            if model_id and not turns[-1].get("modelId"):
                turns[-1]["modelId"] = model_id
            if provider and not turns[-1].get("provider"):
                turns[-1]["provider"] = provider
            continue

        turn: dict[str, Any] = {
            "id": f"turn-{row['id']}",
            "sender": sender,
            "mode": mode,
            "bubbles": [bubble],
        }
        if thought is not None:
            turn["thought"] = thought
        if model_id:
            turn["modelId"] = model_id
        if provider:
            turn["provider"] = provider
        turns.append(turn)

    return turns


def list_conversations(user_id: str) -> list[dict[str, Any]]:
    if not is_uuid(user_id):
        raise ValueError("Invalid user_id UUID")
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text AS id, user_id::text AS user_id, thread_key, title, subtitle,
                       scenario_key, mode, badge, unread_count, last_updated_at, created_at
                FROM conversations
                WHERE user_id = %s
                ORDER BY last_updated_at DESC
                """,
                (user_id,),
            )
            rows = cur.fetchall()
    return [
        {
            "id": r["id"],
            "userId": r["user_id"],
            "title": r["title"],
            "subtitle": r["subtitle"] or "",
            "scenarioKey": r["scenario_key"] or "discover_book",
            "mode": validate_mode(r["mode"]),
            "badge": r.get("badge"),
            "unreadCount": int(r.get("unread_count") or 0),
            "lastUpdatedAt": coerce_ist_iso(r["last_updated_at"]),
            "isDemo": False,
            "turns": [],
        }
        for r in rows
    ]


def create_conversation(
    user_id: str,
    title: str = "New conversation",
    subtitle: str = "Ask about tables, menus, or bookings",
    mode: AgentMode = "concierge",
) -> dict[str, Any]:
    if not is_uuid(user_id):
        raise ValueError("Invalid user_id UUID")
    now = now_ist_datetime()
    thread_key = f"web-{uuid.uuid4().hex[:12]}"
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM users WHERE id = %s", (user_id,))
            if not cur.fetchone():
                raise ValueError(f"Unknown user_id: {user_id}")
            cur.execute(
                """
                INSERT INTO conversations (user_id, thread_key, title, subtitle, scenario_key, mode, last_updated_at, created_at)
                VALUES (%s, %s, %s, %s, 'discover_book', %s, %s, %s)
                RETURNING id::text AS id, user_id::text AS user_id, title, subtitle, scenario_key, mode, badge, unread_count, last_updated_at
                """,
                (user_id, thread_key, title.strip() or "New conversation", subtitle, mode, now, now),
            )
            row = cur.fetchone()
    return {
        "id": row["id"],
        "userId": row["user_id"],
        "title": row["title"],
        "subtitle": row["subtitle"],
        "scenarioKey": row["scenario_key"],
        "mode": validate_mode(row["mode"]),
        "badge": row.get("badge"),
        "unreadCount": int(row.get("unread_count") or 0),
        "lastUpdatedAt": coerce_ist_iso(row["last_updated_at"]),
        "isDemo": False,
        "turns": [],
    }


def get_conversation_detail(conversation_id: str) -> dict[str, Any] | None:
    if not is_uuid(conversation_id):
        return None
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text AS id, user_id::text AS user_id, title, subtitle, scenario_key,
                       mode, badge, unread_count, last_updated_at
                FROM conversations
                WHERE id = %s
                """,
                (conversation_id,),
            )
            conv = cur.fetchone()
            if not conv:
                return None
            cur.execute(
                """
                SELECT id::text AS id, sender, mode, text, card_payload, thought_trace,
                       receipt_status, tapback, sentiment, model_id, provider, created_at
                FROM messages
                WHERE conversation_id = %s
                ORDER BY created_at ASC, id ASC
                """,
                (conversation_id,),
            )
            msg_rows = cur.fetchall()
    return {
        "id": conv["id"],
        "userId": conv["user_id"],
        "title": conv["title"],
        "subtitle": conv["subtitle"] or "",
        "scenarioKey": conv["scenario_key"] or "discover_book",
        "mode": validate_mode(conv["mode"]),
        "badge": conv.get("badge"),
        "unreadCount": int(conv.get("unread_count") or 0),
        "lastUpdatedAt": coerce_ist_iso(conv["last_updated_at"]),
        "isDemo": False,
        "turns": _group_rows_to_turns(msg_rows),
    }


# ---------------------------------------------------------------------------
# 5. Thought Trace & Card Hint Builders
# ---------------------------------------------------------------------------

def _dedupe_card_hints(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the latest card per logical identity (e.g., CONFIRMED overwrites HELD for same code)."""
    by_key: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for card in cards:
        if not isinstance(card, dict) or not card.get("type"):
            continue
        ctype = str(card["type"])
        ident = str(
            card.get("code")
            or card.get("ticketId")
            or card.get("outlet")
            or ctype
        )
        key = f"{ctype}:{ident}"
        if key not in by_key:
            order.append(key)
        by_key[key] = card
    return [by_key[k] for k in order]


def _build_thought_trace(
    result: TurnResult,
    *,
    provider_name: str,
    model_id: str,
) -> dict[str, Any] | None:
    steps: list[dict[str, str]] = []
    for entry in result.tool_trace:
        tool_name = str(entry.get("tool") or "")
        res = entry.get("result")
        note = ""
        if isinstance(res, dict):
            note = str(res.get("thought_note") or res.get("error") or "")
            if not note and tool_name == "switch_mode":
                note = f"Switched context to {res.get('active_mode', result.final_mode)}."
            elif not note and tool_name == "react_with_emoji":
                note = f"Tapback {res.get('emoji', '')} applied." if res.get("reacted") else str(res.get("error") or "Skipped reaction.")
        if not note:
            note = f"Executed {tool_name}."
        steps.append({"tool": tool_name, "note": note})

    if not steps and not result.mode_switches:
        # Still provide a compact trace when router made a live decision or model swapped.
        return {
            "id": f"th-{uuid.uuid4().hex[:8]}",
            "label": f"{result.final_mode.title()} · {model_id}",
            "status": "done",
            "durationLabel": f"{result.latency_ms / 1000:.1f}s" if result.latency_ms else None,
            "steps": [
                {
                    "tool": f"{provider_name}:{model_id}",
                    "note": f"Routed via {result.route.source} ({result.route.reason}).",
                }
            ],
        }

    label = (
        f"Handled in Support · {len(steps)} step{'s' if len(steps) != 1 else ''}"
        if result.final_mode == "support"
        else f"Checked {len(steps)} step{'s' if len(steps) != 1 else ''} · {model_id}"
    )
    return {
        "id": f"th-{uuid.uuid4().hex[:8]}",
        "label": label,
        "status": "done",
        "durationLabel": f"{max(0.1, result.latency_ms / 1000):.1f}s",
        "steps": steps,
    }


# ---------------------------------------------------------------------------
# 6. Core USER_MESSAGE Turn Handler
# ---------------------------------------------------------------------------

def handle_user_message(
    conversation_id: str,
    user_text: str,
    *,
    channel: Channel = "web",
    provider: str | None = None,
    model: str | None = None,
    llm_client: Any = None,
    router: Any = None,
) -> dict[str, Any]:
    """Execute one complete user-driven turn: DB -> PolicyOrchestrator -> Tools -> DB."""
    cleaned_text = (user_text or "").strip()
    if not cleaned_text:
        raise ValueError("Message text cannot be empty.")
    if not is_uuid(conversation_id):
        raise ValueError("Invalid conversation_id UUID.")

    user_dt = now_ist_datetime()
    user_ts_iso = coerce_ist_iso(user_dt)

    # 1. Load conversation, guest profile, prior canonical history, and persist user message.
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text AS id, user_id::text AS user_id, title, mode, subtitle
                FROM conversations
                WHERE id = %s
                """,
                (conversation_id,),
            )
            conv = cur.fetchone()
            if not conv:
                raise LookupError(f"Conversation not found: {conversation_id}")

            user_id = conv["user_id"]
            previous_mode: AgentMode = validate_mode(conv["mode"])

            cur.execute(
                """
                SELECT id::text AS id, sender, mode, text, tool_context, created_at
                FROM messages
                WHERE conversation_id = %s
                ORDER BY created_at ASC, id ASC
                """,
                (conversation_id,),
            )
            prior_rows = cur.fetchall()
            prior_history = _reconstruct_llm_history(prior_rows)
            peer_card, session_state = _load_guest_contexts(cur, user_id)

            cur.execute(
                """
                INSERT INTO messages (conversation_id, sender, mode, text, receipt_status, created_at)
                VALUES (%s, 'user', %s, %s, 'read', %s)
                RETURNING id::text AS id
                """,
                (conversation_id, previous_mode, cleaned_text, user_dt),
            )
            user_msg_id = cur.fetchone()["id"]

            # Auto-title new conversations from the first user message.
            is_first_user_msg = not any(r.get("sender") == "user" for r in prior_rows)
            new_title = conv["title"]
            if is_first_user_msg and (conv["title"] in ("New conversation", "", None)):
                new_title = cleaned_text[:48] + ("…" if len(cleaned_text) > 48 else "")

    # 2. Resolve LLM client (supports mid-conversation model/provider swaps).
    client = llm_client if llm_client is not None else resolve_llm_client(
        provider=provider,
        model=model,
        session_id=conversation_id,
    )
    active_provider = str(getattr(client, "provider_name", None) or provider or "unknown")
    active_model = str(getattr(client, "model", None) or model or "unknown")

    # 3. Run PolicyOrchestrator with USER_MESSAGE trigger and live DB tools.
    orchestrator = PolicyOrchestrator(
        llm_client=client,
        router=router,
        tool_schemas=build_user_driven_tool_schemas(),
        tool_executor=make_db_tool_executor(user_id, user_msg_id),
        reaction_sink=make_reaction_sink(user_msg_id, channel),
    )

    envelope = TurnEnvelope(
        channel=channel,
        trigger=TriggerType.USER_MESSAGE,
        now_ist=user_dt,
    )
    result = orchestrator.run_turn(
        cleaned_text,
        history=prior_history,
        peer_card=peer_card,
        session_state=session_state,
        envelope=envelope,
        previous_mode=previous_mode,
        user_timestamp=user_ts_iso,
    )

    # Read actual winning provider/model AFTER run_turn in case FallbackLLMClient switched.
    active_provider = str(getattr(client, "provider_name", None) or active_provider)
    active_model = str(getattr(client, "model", None) or active_model)

    # 4. Prepare assistant bubbles, tool_context, cards, and timestamps.
    bubbles_text = [b for b in result.output.bubbles if b.strip()] or [result.output.text]
    deduped_cards = _dedupe_card_hints(result.card_hints)
    thought_trace = _build_thought_trace(result, provider_name=active_provider, model_id=active_model)
    # Persist intermediate tool_calls + tool result dicts on the first bubble row.
    intermediate_tool_ctx = [
        m for m in result.turn_messages if m.get("role") == "tool" or (m.get("role") == "assistant" and m.get("tool_calls"))
    ]

    assistant_base_dt = now_ist_datetime()
    # Ensure strictly monotonic ordering after user message even on ultra-fast local/mock runs.
    if assistant_base_dt <= user_dt:
        from datetime import timedelta

        assistant_base_dt = user_dt + timedelta(milliseconds=1)

    bubble_payloads: list[dict[str, Any]] = []
    from datetime import timedelta

    total_bubbles = len(bubbles_text)
    saved_bubbles: list[dict[str, Any]] = []

    with get_conn() as conn:
        with conn.cursor() as cur:
            for idx, btext in enumerate(bubbles_text):
                bdt = assistant_base_dt + timedelta(milliseconds=idx)
                card_for_bubble = deduped_cards[0] if (idx == total_bubbles - 1 and deduped_cards) else None
                bubble_payloads.append(
                    {
                        "text": btext,
                        "card": card_for_bubble,
                        "thought": thought_trace if idx == 0 else None,
                        "tool_ctx": intermediate_tool_ctx if idx == 0 else [],
                        "dt": bdt,
                    }
                )
            # If more than 1 card hint was emitted, append compact card-only bubbles.
            for extra_idx, extra_card in enumerate(deduped_cards[1:], start=1):
                bubble_payloads.append(
                    {
                        "text": None,
                        "card": extra_card,
                        "thought": None,
                        "tool_ctx": [],
                        "dt": assistant_base_dt + timedelta(milliseconds=total_bubbles + extra_idx),
                    }
                )

            for bp in bubble_payloads:
                cur.execute(
                    """
                    INSERT INTO messages (
                        conversation_id, sender, mode, text, card_payload, thought_trace,
                        tool_context, model_id, provider, created_at
                    )
                    VALUES (%s, 'agent', %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s)
                    RETURNING id::text AS id, created_at
                    """,
                    (
                        conversation_id,
                        result.final_mode,
                        bp["text"],
                        json.dumps(bp["card"]) if bp["card"] is not None else None,
                        json.dumps(bp["thought"]) if bp["thought"] is not None else None,
                        json.dumps(bp["tool_ctx"]),
                        active_model,
                        active_provider,
                        bp["dt"],
                    ),
                )
                row = cur.fetchone()
                bobj: dict[str, Any] = {
                    "id": row["id"],
                    "createdAt": coerce_ist_iso(row["created_at"]),
                }
                if bp["text"]:
                    bobj["text"] = bp["text"]
                if bp["card"] is not None:
                    bobj["card"] = bp["card"]
                saved_bubbles.append(bobj)

            last_dt = bubble_payloads[-1]["dt"]
            subtitle_snippet = (bubbles_text[-1] or cleaned_text)[:80]
            cur.execute(
                """
                UPDATE conversations
                SET mode = %s,
                    title = %s,
                    subtitle = %s,
                    last_updated_at = %s
                WHERE id = %s
                """,
                (result.final_mode, new_title, subtitle_snippet, last_dt, conversation_id),
            )

            # Fetch tapback applied by Step 1 reaction tool (if any).
            cur.execute("SELECT tapback FROM messages WHERE id = %s", (user_msg_id,))
            user_tapback = (cur.fetchone() or {}).get("tapback")

            # Best-effort trajectory log for A/B observability.
            try:
                cur.execute(
                    """
                    INSERT INTO ab_trajectories (conversation_id, model_id, bucket, sanitized_trace, latency_ms)
                    VALUES (%s, %s, %s, %s::jsonb, %s)
                    """,
                    (
                        conversation_id,
                        f"{active_provider}:{active_model}",
                        "live",
                        json.dumps(
                            {
                                "mode": result.final_mode,
                                "route_source": result.route.source,
                                "tools": [t["tool"] for t in result.tool_trace],
                                "mode_switches": len(result.mode_switches),
                                "hit_step_cap": result.hit_step_cap,
                            }
                        ),
                        result.latency_ms,
                    ),
                )
            except Exception:
                pass

    user_bubble: dict[str, Any] = {
        "id": user_msg_id,
        "text": cleaned_text,
        "createdAt": user_ts_iso,
        "receipt": "read",
    }
    if user_tapback:
        user_bubble["tapback"] = user_tapback

    agent_turn: dict[str, Any] = {
        "id": f"turn-{saved_bubbles[0]['id']}",
        "sender": "agent",
        "mode": result.final_mode,
        "modelId": active_model,
        "provider": active_provider,
        "bubbles": saved_bubbles,
    }
    if thought_trace is not None:
        agent_turn["thought"] = thought_trace

    return {
        "userMessage": {
            "id": f"turn-{user_msg_id}",
            "sender": "user",
            "mode": previous_mode,
            "bubbles": [user_bubble],
        },
        "agentTurn": agent_turn,
        "conversation": {
            "id": conversation_id,
            "userId": user_id,
            "title": new_title,
            "subtitle": subtitle_snippet,
            "mode": result.final_mode,
            "lastUpdatedAt": coerce_ist_iso(last_dt),
            "isDemo": False,
        },
        "modelUsed": {
            "provider": active_provider,
            "model": active_model,
        },
        "route": {
            "mode": result.route.mode,
            "source": result.route.source,
            "reason": result.route.reason,
            "confidence": result.route.confidence,
            "allergyOrSafety": result.route.allergy_or_safety,
        },
        "policyEvents": [
            {"kind": ev.kind, "mode": ev.mode, "detail": ev.detail}
            for ev in result.policy_events
        ],
    }
