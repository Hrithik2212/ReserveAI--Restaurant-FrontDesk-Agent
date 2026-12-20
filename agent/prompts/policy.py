"""Deterministic dual-mode policy contracts for GoodFoods Hearth.

Single source of truth shared by:
- ``agent/prompts/router.py`` (Decisions API mode selection)
- ``agent/prompts/context.py`` (layered, cache-friendly context assembly)
- ``agent/prompts/humanizer.py`` (deterministic tone/anti-slop enforcement)
- ``agent/prompts/orchestrator.py`` (mode-scoped tool allowlist & turn guards)

Tool names align with ``docs/ARCHITECTURE.md`` plus the two policy control
tools (``react_with_emoji`` and ``switch_mode``). When the dedicated tools
module finalizes schemas, only ``MODE_TOOL_ALLOWLIST`` and
``CATEGORY_METADATA`` need updating here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal

AgentMode = Literal["concierge", "support"]
Channel = Literal["imessage", "web"]
DEFAULT_MODE: AgentMode = "concierge"


class TriggerType(str, Enum):
    USER_MESSAGE = "USER_MESSAGE"
    PRE_ARRIVAL_REMINDER = "PRE_ARRIVAL_REMINDER"
    PRE_ARRIVAL_HEADSUP = "PRE_ARRIVAL_HEADSUP"
    POST_VISIT_FEEDBACK = "POST_VISIT_FEEDBACK"
    ABANDONED_INTENT = "ABANDONED_INTENT"
    NEW_MENU_LAUNCH = "NEW_MENU_LAUNCH"
    WINBACK = "WINBACK"


class RequestCategory(str, Enum):
    # Concierge-owned
    GREETING_SMALLTALK = "greeting_smalltalk"
    DISCOVER_VENUE = "discover_venue"
    DISCOVER_MENU_DIETARY = "discover_menu_dietary"
    CHECK_AVAILABILITY = "check_availability"
    HOLD_BOOKING = "hold_booking"
    CONFIRM_BOOKING = "confirm_booking"
    MODIFY_BOOKING = "modify_booking"
    CANCEL_BOOKING = "cancel_booking"
    MEMORY_UPDATE = "memory_update"
    FEEDBACK_POSITIVE = "feedback_positive"
    PROMO_OFFER_QUERY = "promo_offer_query"
    STAFF_RELAY_NOTE_HOSPITALITY = "staff_relay_note_hospitality"
    # Support-owned
    FEEDBACK_NEGATIVE_GRIEVANCE = "feedback_negative_grievance"
    STAFF_RELAY_NOTE_SAFETY_OPS = "staff_relay_note_safety_ops"
    OPERATIONAL_POLICY_INQUIRY = "operational_policy_inquiry"
    DIETARY_SAFETY_ESCALATION = "dietary_safety_escalation"
    HUMAN_ESCALATION = "human_escalation"
    # Shared
    OUT_OF_SCOPE = "out_of_scope"


@dataclass(frozen=True)
class CategorySpec:
    owner_mode: AgentMode | Literal["either"]
    memory_default: Literal["CALL", "SKIP", "CONDITIONAL"]
    tool_group: tuple[str, ...]
    note: str = ""


CATEGORY_METADATA: dict[RequestCategory, CategorySpec] = {
    RequestCategory.GREETING_SMALLTALK: CategorySpec(
        owner_mode="concierge",
        memory_default="SKIP",
        tool_group=("react_with_emoji",),
    ),
    RequestCategory.DISCOVER_VENUE: CategorySpec(
        owner_mode="concierge",
        memory_default="CONDITIONAL",
        tool_group=("search_restaurants", "get_restaurant_details"),
        note="CALL memory if area/vibe/budget unspecified; SKIP if explicit.",
    ),
    RequestCategory.DISCOVER_MENU_DIETARY: CategorySpec(
        owner_mode="concierge",
        memory_default="CALL",
        tool_group=("search_menu_items",),
        note="Always pull self + companion dietary restrictions before recommending.",
    ),
    RequestCategory.CHECK_AVAILABILITY: CategorySpec(
        owner_mode="concierge",
        memory_default="CONDITIONAL",
        tool_group=("check_availability",),
        note="SKIP if venue/date/slot/party explicit; CALL if 'usual'/'same'.",
    ),
    RequestCategory.HOLD_BOOKING: CategorySpec(
        owner_mode="concierge",
        memory_default="CONDITIONAL",
        tool_group=("hold_table",),
        note="SKIP if all 5 fields explicit; CALL if name/diet note missing.",
    ),
    RequestCategory.CONFIRM_BOOKING: CategorySpec(
        owner_mode="concierge",
        memory_default="SKIP",
        tool_group=("confirm_booking",),
    ),
    RequestCategory.MODIFY_BOOKING: CategorySpec(
        owner_mode="concierge",
        memory_default="CONDITIONAL",
        tool_group=("modify_booking",),
    ),
    RequestCategory.CANCEL_BOOKING: CategorySpec(
        owner_mode="concierge",
        memory_default="CONDITIONAL",
        tool_group=("cancel_booking",),
    ),
    RequestCategory.MEMORY_UPDATE: CategorySpec(
        owner_mode="concierge",
        memory_default="SKIP",
        tool_group=("save_memory",),
    ),
    RequestCategory.FEEDBACK_POSITIVE: CategorySpec(
        owner_mode="concierge",
        memory_default="SKIP",
        tool_group=("record_feedback", "generate_review_link"),
    ),
    RequestCategory.PROMO_OFFER_QUERY: CategorySpec(
        owner_mode="concierge",
        memory_default="CALL",
        tool_group=("issue_offer",),
    ),
    RequestCategory.STAFF_RELAY_NOTE_HOSPITALITY: CategorySpec(
        owner_mode="concierge",
        memory_default="CONDITIONAL",
        tool_group=("relay_staff_note",),
        note="Harmless occasion/seating/late-arrival notes only.",
    ),
    RequestCategory.FEEDBACK_NEGATIVE_GRIEVANCE: CategorySpec(
        owner_mode="support",
        memory_default="CALL",
        tool_group=("record_feedback", "create_support_ticket"),
    ),
    RequestCategory.STAFF_RELAY_NOTE_SAFETY_OPS: CategorySpec(
        owner_mode="support",
        memory_default="CALL",
        tool_group=("relay_staff_note", "create_support_ticket"),
        note="Kitchen allergy alerts, safety issues, accessibility/ops escalations.",
    ),
    RequestCategory.OPERATIONAL_POLICY_INQUIRY: CategorySpec(
        owner_mode="support",
        memory_default="SKIP",
        tool_group=("get_restaurant_details", "create_support_ticket"),
    ),
    RequestCategory.DIETARY_SAFETY_ESCALATION: CategorySpec(
        owner_mode="support",
        memory_default="CALL",
        tool_group=("relay_staff_note", "create_support_ticket"),
        note="Mandatory memory recall + zero guessing on allergens.",
    ),
    RequestCategory.HUMAN_ESCALATION: CategorySpec(
        owner_mode="support",
        memory_default="CALL",
        tool_group=("escalate_to_human", "create_support_ticket"),
    ),
    RequestCategory.OUT_OF_SCOPE: CategorySpec(
        owner_mode="either",
        memory_default="SKIP",
        tool_group=(),
    ),
}


# Hard-enforced per-mode tool allowlists.
# - react_with_emoji: Concierge only (never in Support).
# - generate_review_link: Concierge only (unhappy guests never get review links).
# - create_support_ticket / escalate_to_human: Support only.
# - relay_staff_note: Shared with explicit policy boundary (Concierge = hospitality
#   notes like birthday/late arrival; Support = allergy/safety/incident notes).
# - switch_mode: Shared escape hatch when Decisions API misroutes or on mixed turns.
MODE_TOOL_ALLOWLIST: dict[AgentMode, frozenset[str]] = {
    "concierge": frozenset(
        {
            "react_with_emoji",
            "recall_memory",
            "save_memory",
            "search_restaurants",
            "get_restaurant_details",
            "search_menu_items",
            "get_offers_and_programs",
            "dietary_guardrail_check",
            "check_availability",
            "hold_table",
            "confirm_booking",
            "modify_booking",
            "cancel_booking",
            "get_booking",
            "record_feedback",
            "generate_review_link",
            "schedule_followup",
            "issue_offer",
            "relay_staff_note",
            "switch_mode",
        }
    ),
    "support": frozenset(
        {
            "recall_memory",
            "save_memory",
            "get_restaurant_details",
            "dietary_guardrail_check",
            "get_booking",
            "check_support_tickets",
            "record_feedback",
            "relay_staff_note",
            "create_support_ticket",
            "escalate_to_human",
            "switch_mode",
        }
    ),
}

# Reaction keys kept as convenient shorthand aliases (not an enum limit).
REACTION_KEYS: dict[str, str] = {
    "love": "❤️",
    "ack": "👍",
    "hype": "🔥",
}

# Broad Unicode emoji matcher covering emoticons, pictographs, food, flags, symbols,
# dingbats, keycaps, variation selectors, and ZWJ sequences.
EMOJI_RE = re.compile(
    "(?:"
    "[0-9#*]\uFE0F?\u20E3"
    "|"
    "["
    "\U0001F1E6-\U0001F1FF"
    "\U0001F300-\U0001FAFF"
    "\U00002300-\U000023FF"
    "\U00002600-\U000027BF"
    "\U00002B50\U00002B55"
    "\u203C\u2049"
    "\u200D\uFE0F"
    "]+"
    ")",
    flags=re.UNICODE,
)

_EMOJI_BASE_RE = re.compile(
    "["
    "\U0001F1E6-\U0001F1FF"
    "\U0001F300-\U0001FAFF"
    "\U00002300-\U000023FF"
    "\U00002600-\U000027BF"
    "\U00002B50\U00002B55"
    "\u203C\u2049"
    "\u20E3"
    "]",
    flags=re.UNICODE,
)


def is_valid_emoji(value: str) -> bool:
    """Return True if ``value`` is a short, non-empty Unicode emoji reaction."""
    cleaned = (value or "").strip()
    if not cleaned or len(cleaned) > 16:
        return False
    return bool(EMOJI_RE.fullmatch(cleaned) and _EMOJI_BASE_RE.search(cleaned))


@dataclass(frozen=True)
class PolicyLimits:
    max_steps: int = 10
    max_mode_switches: int = 1
    max_reactions_per_turn: int = 1
    # Decisions API routing thresholds (default is always concierge).
    support_route_threshold: float = 0.65
    grievance_route_threshold: float = 0.60
    safety_route_threshold: float = 0.45
    # Humanization & emoji gating
    emoji_affinity_inline_min: float = 0.20
    max_inline_emojis_concierge: int = 3
    max_bubbles: int = 3
    max_bubble_chars: int = 280
    # Context token budgets (approx 4 chars/token)
    max_rolling_summary_tokens: int = 350
    max_history_tokens: int = 1200
    max_history_messages: int = 12
    keep_full_tool_turns: int = 2


DEFAULT_LIMITS = PolicyLimits()


# Grounded operational constants injected into dynamic turn context.
OPERATIONAL_POLICY_FACTS: dict[str, Any] = {
    "brand": "GoodFoods Hearth",
    "currency": "INR",
    "hold_ttl_minutes": 5,
    "arrival_grace_minutes": 15,
    "slot_hours": "11:00-22:30 (30-min slots)",
    "quiet_hours_ist": "22:00-09:30",
    "max_venue_recommendations": 3,
    "default_support_sla_minutes": 30,
}


# Control tool schemas (OpenAI-compatible function-calling format).
# The tools branch can import and merge these directly into its full MCP registry.
CONTROL_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "react_with_emoji",
            "description": (
                "Add a tapback reaction to the user's latest message using ANY fitting Unicode "
                "emoji (e.g., 🍕, 🔥, ❤️, 👍, 🙌, ✨, 🎉, 😍, 😋, 👌, 🥳, 🫶, 😂, 🗓️, 🥂). "
                "Concierge mode only, at most once per turn. Use frequently on friendly, casual, "
                "food, booking, discovery, confirmation, thank-you, or celebration messages — "
                "pick the most expressive emoji that matches the guest's vibe. Never use on "
                "complaints, negative feedback, allergy/safety worries, proactive triggers, or "
                "when emoji_affinity is 0.0."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "emoji": {
                        "type": "string",
                        "description": (
                            "Any single Unicode emoji that best fits the guest's message "
                            "(freeform — not limited to a fixed enum)."
                        ),
                    },
                    "reason": {
                        "type": "string",
                        "description": "Brief internal rationale for the reaction.",
                    },
                },
                "required": ["emoji", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "switch_mode",
            "description": (
                "Switch active agent mode mid-turn when the request needs tools or "
                "handling outside the current mode (e.g., concierge -> support for "
                "complaints/tickets/allergy safety escalations, or support -> concierge "
                "after support items are resolved on a mixed turn). Max 1 switch per turn."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "target_mode": {
                        "type": "string",
                        "enum": ["concierge", "support"],
                    },
                    "reason": {
                        "type": "string",
                        "description": "Why the mode switch is required.",
                    },
                    "completed_categories": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Request categories already resolved before switching.",
                    },
                    "pending_categories": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Remaining categories for the target mode to handle.",
                    },
                },
                "required": ["target_mode", "reason"],
            },
        },
    },
]


def is_tool_allowed(mode: AgentMode, tool_name: str) -> bool:
    """Return True iff ``tool_name`` is permitted in ``mode``."""
    allowlist = MODE_TOOL_ALLOWLIST.get(mode)
    if allowlist is None:
        return False
    return tool_name in allowlist


def filter_tool_schemas(
    schemas: list[dict[str, Any]],
    mode: AgentMode,
) -> list[dict[str, Any]]:
    """Return only tool schemas allowed for ``mode`` (preserving input order)."""
    allowlist = MODE_TOOL_ALLOWLIST[mode]
    out: list[dict[str, Any]] = []
    for schema in schemas:
        fn = schema.get("function") or {}
        name = fn.get("name") or schema.get("name")
        if name in allowlist:
            out.append(schema)
    return out


def validate_mode(mode: str | None) -> AgentMode:
    """Normalize arbitrary mode string to a valid ``AgentMode`` (defaults to concierge)."""
    if mode == "support":
        return "support"
    return DEFAULT_MODE


def effective_emoji_affinity(
    mode: AgentMode,
    user_emoji_affinity: float,
    *,
    allergy_or_safety: bool = False,
) -> float:
    """Clamp emoji affinity and force 0.0 in support or allergy/safety contexts."""
    if mode == "support" or allergy_or_safety:
        return 0.0
    try:
        val = float(user_emoji_affinity)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, val))


def max_inline_emojis(
    mode: AgentMode,
    user_emoji_affinity: float,
    *,
    allergy_or_safety: bool = False,
    limits: PolicyLimits = DEFAULT_LIMITS,
) -> int:
    """Return the maximum inline emojis permitted in the outgoing text reply."""
    aff = effective_emoji_affinity(
        mode, user_emoji_affinity, allergy_or_safety=allergy_or_safety
    )
    if aff < limits.emoji_affinity_inline_min:
        return 0
    return limits.max_inline_emojis_concierge
