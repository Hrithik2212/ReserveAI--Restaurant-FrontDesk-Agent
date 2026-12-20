"""Pydantic v2 input models + OpenAI/Gemini-compatible TOOL_SCHEMAS for V1 MCP tools.

Catering (BrikMobile) is intentionally excluded from V1.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SearchRestaurantsArgs(BaseModel):
    city: str | None = None
    area: str | None = None
    party_size: int | None = Field(default=None, ge=1)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_cost: int | None = Field(default=None, ge=0)
    tag: str | None = None
    program: str | None = None
    outdoor: bool | None = None
    parking: bool | None = None
    wheelchair_accessible: bool | None = None
    limit: int = Field(default=5, ge=1, le=25)


class GetRestaurantDetailsArgs(BaseModel):
    venue_id_or_slug: str


class SearchMenuItemsArgs(BaseModel):
    query: str
    venue_id_or_slug: str | None = None
    category: str | None = None
    max_price: int | None = Field(default=None, ge=0)
    new_launch_only: bool = False
    limit: int = Field(default=8, ge=1, le=20)
    force_bm25: bool = False


class GetOffersAndProgramsArgs(BaseModel):
    venue_id_or_slug: str | None = None
    promo_type: Literal["offer", "program"] | None = None


class DietaryGuardrailCheckArgs(BaseModel):
    menu_item_codes: list[str]
    subject_profiles: list[str] | str
    strictness_level: Literal["standard", "strict", "severe_allergy"] = "standard"
    user_id: str | None = None
    candidate_message_text: str | None = None


class CheckAvailabilityArgs(BaseModel):
    venue_id_or_slug: str
    booking_date: str = Field(..., description="YYYY-MM-DD")
    slot: str = Field(..., description="HH:MM (30-min intervals, 11:00-22:30)")
    party_size: int = Field(..., ge=1)
    preferred_zone: str | None = None


class HoldTableArgs(BaseModel):
    venue_id_or_slug: str
    booking_date: str
    slot: str
    party_size: int = Field(..., ge=1)
    guest_name: str
    user_id: str | None = None
    guest_phone: str | None = None
    preferred_zone: str | None = None
    dietary_note: str | None = None
    occasion_note: str | None = None
    hold_ttl_seconds: int = Field(default=300, ge=1, le=900)


class ConfirmBookingArgs(BaseModel):
    booking_id_or_code: str


class ModifyBookingArgs(BaseModel):
    booking_id_or_code: str
    new_date: str | None = None
    new_slot: str | None = None
    new_party_size: int | None = Field(default=None, ge=1)
    preferred_zone: str | None = None


class CancelBookingArgs(BaseModel):
    booking_id_or_code: str
    reason: str | None = None


class GetBookingArgs(BaseModel):
    booking_id_or_code: str


class RecallMemoryArgs(BaseModel):
    user_id: str
    query: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class SaveMemoryArgs(BaseModel):
    user_id: str
    subject: str
    category: str
    content: str
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    source_msg_id: str | None = None


class RecordFeedbackArgs(BaseModel):
    user_id: str
    venue_id_or_slug: str
    rating: int = Field(..., ge=1, le=5)
    sentiment: Literal["positive", "neutral", "negative"]
    comment: str = ""
    reservation_id: str | None = None
    receipt_id: str | None = None


class GenerateReviewLinkArgs(BaseModel):
    venue_id_or_slug: str
    draft_snippet: str
    user_id: str | None = None
    feedback_id: str | None = None


class IssueOfferArgs(BaseModel):
    user_id: str
    tag: str
    title: str
    perk_desc: str
    valid_days: int = Field(default=7, ge=1, le=90)
    discount_meta: dict[str, Any] | None = None


class ScheduleFollowupArgs(BaseModel):
    user_id: str
    event_type: str
    run_at_iso: str
    idempotency_key: str
    reservation_id: str | None = None
    payload: dict[str, Any] | None = None


class ReactToMessageArgs(BaseModel):
    message_id: str
    reaction: str = Field(..., description="Any Unicode emoji (e.g. 🍕, ❤️, 👍, 🔥, 🎉, ✨), or shorthand love/like/fire/laugh/emphasize/question")
    action: Literal["set", "remove"] = "set"
    actor: Literal["agent", "user"] = "agent"
    channel: str = "web"
    reason: str = ""


class CheckSupportTicketsArgs(BaseModel):
    user_id: str
    status: str | None = None


class CreateSupportTicketArgs(BaseModel):
    user_id: str
    venue_id_or_slug: str
    category: str
    severity: Literal["low", "medium", "high", "critical"]
    summary: str
    reservation_id: str | None = None
    preferred_followup: str | None = None


class RelayStaffNoteArgs(BaseModel):
    venue_id_or_slug: str
    note_text: str
    note_type: str = "host_stand"
    reservation_id: str | None = None
    user_id: str | None = None


class EscalateToHumanArgs(BaseModel):
    ticket_id_or_code: str
    brief_summary: str
    assigned_to: str = "shift_manager"


TOOL_INPUT_MODELS: dict[str, type[BaseModel]] = {
    "search_restaurants": SearchRestaurantsArgs,
    "get_restaurant_details": GetRestaurantDetailsArgs,
    "search_menu_items": SearchMenuItemsArgs,
    "get_offers_and_programs": GetOffersAndProgramsArgs,
    "dietary_guardrail_check": DietaryGuardrailCheckArgs,
    "check_availability": CheckAvailabilityArgs,
    "hold_table": HoldTableArgs,
    "confirm_booking": ConfirmBookingArgs,
    "modify_booking": ModifyBookingArgs,
    "cancel_booking": CancelBookingArgs,
    "get_booking": GetBookingArgs,
    "recall_memory": RecallMemoryArgs,
    "save_memory": SaveMemoryArgs,
    "record_feedback": RecordFeedbackArgs,
    "generate_review_link": GenerateReviewLinkArgs,
    "issue_offer": IssueOfferArgs,
    "schedule_followup": ScheduleFollowupArgs,
    "react_to_message": ReactToMessageArgs,
    "check_support_tickets": CheckSupportTicketsArgs,
    "create_support_ticket": CreateSupportTicketArgs,
    "relay_staff_note": RelayStaffNoteArgs,
    "escalate_to_human": EscalateToHumanArgs,
}

TOOL_DESCRIPTIONS: dict[str, str] = {
    "search_restaurants": "Filter and rank GoodFood Hearth outlets across Bengaluru, Chennai, and Hyderabad.",
    "get_restaurant_details": "Fetch full outlet metadata, table summary by zone, hours, programs, and hold policy.",
    "search_menu_items": "Hybrid category-chunk vector + BM25 search over the 197-item menu with automatic BM25 fallback.",
    "get_offers_and_programs": "Query active offers (Unlimited Pizza, Focaccia Lunch, Mini Pizzas) and programs.",
    "dietary_guardrail_check": "Model-driven allergen/dietary safety check over full dish prose and companion profiles.",
    "check_availability": "Check table-level slot capacity and suggest matching tables or nearby open slots.",
    "hold_table": "Place an atomic 5-minute table-level hold (supports combinable tables).",
    "confirm_booking": "Confirm a held booking idempotently and enqueue pre-arrival reminders.",
    "modify_booking": "Reallocate table(s), increment slot_version, and reschedule queued reminders.",
    "cancel_booking": "Cancel booking, release table(s), and cascade-cancel pending reminders.",
    "get_booking": "Fetch reservation details, assigned table(s), and attached staff notes.",
    "recall_memory": "Retrieve guest Peer Card, companion dietary notes, recent visits, and relevant memories.",
    "save_memory": "Persist a durable guest or companion observation with optional vector embedding.",
    "record_feedback": "Log post-visit rating and sentiment; flags negative feedback to suppress review prompts.",
    "generate_review_link": "Build Google Maps writereview deep-link + copyable draft (refused for negative visits).",
    "issue_offer": "Issue a single-use, time-bounded Embers Circle return perk code.",
    "schedule_followup": "Schedule an idempotent future trigger respecting 22:00-09:30 IST quiet hours & caps.",
    "react_to_message": "Set or remove any Unicode emoji tapback reaction (blocked in Support Mode, complaints, allergy alerts, low affinity).",
    "check_support_tickets": "List open or historical support tickets for a guest.",
    "create_support_ticket": "Create a structured grievance/inquiry ticket with severity-based SLA.",
    "relay_staff_note": "Push a live host-stand or kitchen allergy note to an outlet.",
    "escalate_to_human": "Escalate a ticket to a shift manager and pause bot auto-replies.",
}


def build_tool_schemas() -> list[dict[str, Any]]:
    schemas: list[dict[str, Any]] = []
    for name, model in TOOL_INPUT_MODELS.items():
        schemas.append({
            "type": "function",
            "function": {
                "name": name,
                "description": TOOL_DESCRIPTIONS[name],
                "parameters": model.model_json_schema(),
            },
        })
    return schemas


TOOL_SCHEMAS = build_tool_schemas()
