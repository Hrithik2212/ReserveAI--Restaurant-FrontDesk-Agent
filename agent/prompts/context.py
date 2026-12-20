"""Cache-friendly, token-budgeted context assembly for GoodFoods Hearth.

Layer order (maximizes KV/prompt prefix caching on Gemma 4 / Gemini / Groq):
  L1. Static policy prompt (``concierge.md`` or ``support.md``)
  L2. Dynamic turn envelope (IST timestamp, channel, trigger, policy facts, emoji budget)
  L3. Compact guest state (Peer Card, active reservations, open tickets, optional handoff)
  L4. Rolling conversation summary (token-capped)
  L5. Sliding verbatim message window (old tool JSON outputs compacted to stubs)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from agent.compat import annotate_message_timestamps

from .policy import (
    DEFAULT_LIMITS,
    OPERATIONAL_POLICY_FACTS,
    AgentMode,
    Channel,
    PolicyLimits,
    TriggerType,
    effective_emoji_affinity,
    max_inline_emojis,
)

PROMPTS_DIR = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30), name="IST")

_PROMPT_CACHE: dict[AgentMode, str] = {}
_REWRITE_PROMPT_CACHE: str | None = None


def estimate_tokens(text: str) -> int:
    """Fast conservative char-to-token heuristic (~4 chars per token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Trim text cleanly to stay inside ``max_tokens``."""
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 3].rstrip() + "..."


def load_system_prompt(mode: AgentMode, *, use_cache: bool = True) -> str:
    """Load the static mode policy prompt from ``agent/prompts/<mode>.md``."""
    if use_cache and mode in _PROMPT_CACHE:
        return _PROMPT_CACHE[mode]
    path = PROMPTS_DIR / f"{mode}.md"
    content = path.read_text(encoding="utf-8").strip()
    _PROMPT_CACHE[mode] = content
    return content


def load_humanizer_prompt(*, use_cache: bool = True) -> str:
    """Load the conditional humanizer rewrite prompt template."""
    global _REWRITE_PROMPT_CACHE
    if use_cache and _REWRITE_PROMPT_CACHE is not None:
        return _REWRITE_PROMPT_CACHE
    path = PROMPTS_DIR / "humanizer_rewrite.md"
    content = path.read_text(encoding="utf-8").strip()
    _REWRITE_PROMPT_CACHE = content
    return content


def clear_prompt_cache() -> None:
    """Clear in-memory prompt caches (useful in tests or hot-reload)."""
    global _REWRITE_PROMPT_CACHE
    _PROMPT_CACHE.clear()
    _REWRITE_PROMPT_CACHE = None


@dataclass
class PeerCardContext:
    name: str = "Guest"
    home_city: str = "Bengaluru"
    preferred_areas: list[str] = field(default_factory=list)
    dietary_summary: list[str] = field(default_factory=list)
    companions_diet: list[dict[str, Any]] = field(default_factory=list)
    favorite_dishes: list[str] = field(default_factory=list)
    embers_points: int = 0
    emoji_affinity: float = 0.35
    rolling_summary: str = ""


@dataclass
class SessionStateContext:
    active_reservations: list[dict[str, Any]] = field(default_factory=list)
    open_tickets: list[dict[str, Any]] = field(default_factory=list)
    last_receipt: dict[str, Any] | None = None


@dataclass
class TurnEnvelope:
    channel: Channel = "web"
    trigger: TriggerType = TriggerType.USER_MESSAGE
    now_ist: datetime | None = None
    allergy_or_safety: bool = False
    trigger_payload: dict[str, Any] | None = None


@dataclass
class HandoffEnvelope:
    """Structured state passed when ``switch_mode`` swaps prompts mid-turn."""

    from_mode: AgentMode
    to_mode: AgentMode
    reason: str
    completed_categories: list[str] = field(default_factory=list)
    pending_categories: list[str] = field(default_factory=list)


def _compact_tool_payload(content: str, tool_name: str | None = None) -> str:
    """Shrink bulky historical tool JSON outputs while preserving IDs/statuses/counts.

    Handles both flat dicts and V1 MCP ``{"ok", "data", "thought_note", "card_hint", "error"}`` envelopes.
    """
    if len(content) <= 220:
        return content
    try:
        raw = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return truncate_to_tokens(content, 55)

    if not isinstance(raw, dict):
        return truncate_to_tokens(content, 55)

    # Unwrap V1 MCP response envelope when present while keeping ok/error.
    envelope_meta: dict[str, Any] = {}
    if "ok" in raw and "data" in raw and isinstance(raw.get("data"), dict):
        envelope_meta["ok"] = raw["ok"]
        if raw.get("error"):
            envelope_meta["error"] = raw["error"]
        data = raw["data"]
    else:
        data = raw

    summary: dict[str, Any] = dict(envelope_meta)
    if tool_name:
        summary["_tool"] = tool_name
    for key in (
        "booking_id",
        "booking_code",
        "ticket_id",
        "ticket_code",
        "venue",
        "venue_id",
        "venue_name",
        "date",
        "booking_date",
        "slot",
        "party_size",
        "status",
        "held",
        "confirmed",
        "modified",
        "cancelled",
        "available",
        "total_matched",
        "verdict",
        "error",
        "ok",
    ):
        if key in data and key not in summary:
            summary[key] = data[key]

    # Also unwrap nested reservation/ticket records if present.
    for nested_key in ("reservation", "booking", "ticket", "feedback", "offer"):
        nested = data.get(nested_key)
        if isinstance(nested, dict):
            for field_name in ("booking_code", "ticket_code", "status", "booking_date", "slot", "party_size", "code"):
                if field_name in nested and field_name not in summary:
                    summary[field_name] = nested[field_name]

    for list_key in ("venues", "items", "memories", "results", "tickets", "offers"):
        val = data.get(list_key)
        if isinstance(val, list):
            summary[f"{list_key}_count"] = len(val)
            ids = [
                str(
                    x.get("slug")
                    or x.get("item_code")
                    or x.get("ticket_code")
                    or x.get("booking_code")
                    or x.get("id")
                    or x.get("name")
                    or ""
                )
                for x in val[:3]
                if isinstance(x, dict)
            ]
            ids = [i for i in ids if i]
            if ids:
                summary[f"{list_key}_top"] = ids

    compact = json.dumps(summary if summary else {"compacted": True})
    return compact


def compact_history(
    messages: list[dict[str, Any]],
    *,
    limits: PolicyLimits = DEFAULT_LIMITS,
) -> list[dict[str, Any]]:
    """Trim history to fit ``max_history_messages`` and ``max_history_tokens``.

    - Preserves non-system messages only (L1 static prompt & L2–L4 dynamic block
      are always prepended freshly).
    - Compacts bulky ``role == "tool"`` payloads older than the last
      ``keep_full_tool_turns`` user turns.
    """
    non_system = [dict(m) for m in messages if m.get("role") != "system"]
    if not non_system:
        return []

    # Identify index boundary after which full tool payloads stay intact.
    user_indices = [i for i, m in enumerate(non_system) if m.get("role") == "user"]
    full_tool_start = (
        user_indices[-limits.keep_full_tool_turns]
        if len(user_indices) >= limits.keep_full_tool_turns
        else 0
    )

    compacted: list[dict[str, Any]] = []
    for idx, msg in enumerate(non_system):
        if msg.get("role") == "tool" and idx < full_tool_start:
            content = str(msg.get("content") or "")
            msg["content"] = _compact_tool_payload(content, msg.get("name"))
        compacted.append(msg)

    # Cap by message count first (never cut mid-assistant/tool pair from the front).
    if len(compacted) > limits.max_history_messages:
        compacted = compacted[-limits.max_history_messages :]
    while compacted and compacted[0].get("role") == "tool":
        compacted.pop(0)

    # Cap by token budget, dropping oldest messages safely.
    def _msg_tokens(m: dict[str, Any]) -> int:
        extra = json.dumps(m["tool_calls"]) if m.get("tool_calls") else ""
        return estimate_tokens(str(m.get("content") or "") + extra) + 4

    total = sum(_msg_tokens(m) for m in compacted)
    while compacted and total > limits.max_history_tokens and len(compacted) > 1:
        dropped = compacted.pop(0)
        total -= _msg_tokens(dropped)
        while compacted and compacted[0].get("role") == "tool" and len(compacted) > 1:
            dropped_tool = compacted.pop(0)
            total -= _msg_tokens(dropped_tool)

    return compacted


def _render_dynamic_context(
    mode: AgentMode,
    peer_card: PeerCardContext | None,
    session_state: SessionStateContext | None,
    envelope: TurnEnvelope,
    *,
    rolling_summary: str = "",
    handoff: HandoffEnvelope | None = None,
    limits: PolicyLimits = DEFAULT_LIMITS,
) -> str:
    now = envelope.now_ist.astimezone(IST) if envelope.now_ist else datetime.now(IST)
    raw_aff = peer_card.emoji_affinity if peer_card else 0.35
    aff = effective_emoji_affinity(
        mode, raw_aff, allergy_or_safety=envelope.allergy_or_safety
    )
    inline_cap = max_inline_emojis(
        mode,
        raw_aff,
        allergy_or_safety=envelope.allergy_or_safety,
        limits=limits,
    )

    lines: list[str] = [
        "## Dynamic Turn Context",
        f"- active_mode: {mode}",
        f"- current_time_ist: {now.strftime('%Y-%m-%d %H:%M %Z')} ({now.strftime('%A')})",
        f"- channel: {envelope.channel}",
        f"- trigger: {envelope.trigger.value}",
        f"- emoji_affinity: {aff:.2f} (max_inline_emojis={inline_cap})",
        (
            f"- policy_facts: hold_ttl={OPERATIONAL_POLICY_FACTS['hold_ttl_minutes']}m, "
            f"grace_window={OPERATIONAL_POLICY_FACTS['arrival_grace_minutes']}m, "
            f"hours={OPERATIONAL_POLICY_FACTS['slot_hours']}, "
            f"currency={OPERATIONAL_POLICY_FACTS['currency']}, "
            f"max_venues={OPERATIONAL_POLICY_FACTS['max_venue_recommendations']}, "
            f"default_support_sla={OPERATIONAL_POLICY_FACTS['default_support_sla_minutes']}m"
        ),
    ]
    if envelope.allergy_or_safety:
        lines.append(
            "- safety_flag: ALLERGY_OR_SAFETY_ACTIVE (mandatory recall_memory, zero emojis, zero guessing)"
        )
    if peer_card is not None and peer_card.name and peer_card.name.strip():
        lines.append(f"- guest_name: {peer_card.name.strip()}")
    if envelope.trigger_payload:
        lines.append(
            f"- trigger_payload: {json.dumps(envelope.trigger_payload, ensure_ascii=False)}"
        )

    # L3: Compact Guest State
    if peer_card is not None:
        compact_card = {
            "name": peer_card.name,
            "home_city": peer_card.home_city,
            "preferred_areas": peer_card.preferred_areas[:4],
            "dietary_summary": peer_card.dietary_summary[:6],
            "companions_diet": peer_card.companions_diet[:5],
            "favorite_dishes": peer_card.favorite_dishes[:5],
            "embers_points": peer_card.embers_points,
        }
        lines.append("")
        lines.append("### Guest Peer Card")
        lines.append(json.dumps(compact_card, ensure_ascii=False))

    if session_state is not None:
        state_obj: dict[str, Any] = {}
        if session_state.active_reservations:
            state_obj["active_reservations"] = session_state.active_reservations[:4]
        if session_state.open_tickets:
            state_obj["open_tickets"] = session_state.open_tickets[:4]
        if session_state.last_receipt:
            state_obj["last_receipt"] = session_state.last_receipt
        if state_obj:
            lines.append("")
            lines.append("### Active Session State")
            lines.append(json.dumps(state_obj, ensure_ascii=False))

    # L4: Rolling Summary (token-capped)
    summary_text = (rolling_summary or (peer_card.rolling_summary if peer_card else "")).strip()
    if summary_text:
        lines.append("")
        lines.append("### Rolling Conversation Summary")
        lines.append(truncate_to_tokens(summary_text, limits.max_rolling_summary_tokens))

    # Optional mid-turn mode-switch handover envelope
    if handoff is not None:
        lines.append("")
        lines.append("### Mid-Turn Mode Handoff Envelope")
        lines.append(
            json.dumps(
                {
                    "from_mode": handoff.from_mode,
                    "to_mode": handoff.to_mode,
                    "reason": handoff.reason,
                    "completed_categories": handoff.completed_categories,
                    "pending_categories": handoff.pending_categories,
                    "instruction": (
                        "Do NOT repeat completed work or mention any mode switch to the guest. "
                        "Finish pending_categories and send one cohesive reply."
                    ),
                },
                ensure_ascii=False,
            )
        )

    return "\n".join(lines)


def build_messages(
    *,
    mode: AgentMode,
    history: list[dict[str, Any]],
    peer_card: PeerCardContext | None = None,
    session_state: SessionStateContext | None = None,
    envelope: TurnEnvelope | None = None,
    rolling_summary: str = "",
    handoff: HandoffEnvelope | None = None,
    limits: PolicyLimits = DEFAULT_LIMITS,
) -> list[dict[str, Any]]:
    """Build the ordered, cache-friendly message list for the LLM call.

    Keeping L1 static as its own first ``system`` message maximizes provider
    prompt caching across users sharing the same mode.
    """
    env = envelope or TurnEnvelope()
    static_prompt = load_system_prompt(mode)
    dynamic_block = _render_dynamic_context(
        mode,
        peer_card,
        session_state,
        env,
        rolling_summary=rolling_summary,
        handoff=handoff,
        limits=limits,
    )
    # History capping and compaction disabled for now: preserve full non-system history.
    window = [dict(m) for m in history if m.get("role") != "system"]
    window = annotate_message_timestamps(window)
    return [
        {"role": "system", "content": static_prompt},
        {"role": "system", "content": dynamic_block},
        *window,
    ]
