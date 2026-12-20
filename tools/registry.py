"""Allowlist dispatcher validating all MCP tool calls through Pydantic v2."""

from __future__ import annotations

from typing import Any, Callable

from pydantic import ValidationError

from . import booking, discovery, lifecycle, memory, reactions, safety, support
from .common import err_response
from .schemas import TOOL_INPUT_MODELS

TOOL_HANDLERS: dict[str, Callable[..., dict[str, Any]]] = {
    "search_restaurants": discovery.search_restaurants,
    "get_restaurant_details": discovery.get_restaurant_details,
    "search_menu_items": discovery.search_menu_items,
    "get_offers_and_programs": discovery.get_offers_and_programs,
    "dietary_guardrail_check": safety.dietary_guardrail_check,
    "check_availability": booking.check_availability,
    "hold_table": booking.hold_table,
    "confirm_booking": booking.confirm_booking,
    "modify_booking": booking.modify_booking,
    "cancel_booking": booking.cancel_booking,
    "get_booking": booking.get_booking,
    "recall_memory": memory.recall_memory,
    "save_memory": memory.save_memory,
    "record_feedback": lifecycle.record_feedback,
    "generate_review_link": lifecycle.generate_review_link,
    "issue_offer": lifecycle.issue_offer,
    "schedule_followup": lifecycle.schedule_followup,
    "react_to_message": reactions.react_to_message,
    "check_support_tickets": support.check_support_tickets,
    "create_support_ticket": support.create_support_ticket,
    "relay_staff_note": support.relay_staff_note,
    "escalate_to_human": support.escalate_to_human,
}


def dispatch_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate arguments and execute an allowlisted V1 MCP tool."""
    handler = TOOL_HANDLERS.get(name)
    model = TOOL_INPUT_MODELS.get(name)
    if handler is None or model is None:
        return err_response(f"Unknown or disallowed tool: {name}")
    try:
        validated = model.model_validate(args or {})
        return handler(**validated.model_dump())
    except ValidationError as exc:
        return err_response(f"Invalid arguments for '{name}': {exc.errors()[0]['msg']}", data={"errors": exc.errors()})
    except Exception as exc:
        return err_response(f"Tool '{name}' failed: {exc}")
