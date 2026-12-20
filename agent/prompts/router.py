"""Mode router backed by the Gemini Decisions API (``gemini-decision-2``).

Evaluates 3 independent typed questions in one prefill pass (0 output tokens):
1. ``mode`` (``choice``: ``concierge`` vs ``support``)
2. ``is_grievance_or_ops`` (``noul``) — catches complaints/refunds/ops edge cases
   even inside mixed turns so Support runs first.
3. ``is_allergy_or_safety`` (``noul``) — catches severe allergy/cross-contamination
   risks with a lower, conservative routing threshold.

Per design policy:
- Default and offline/error fallback is **always** ``concierge``.
- No reaction hint is computed here; Concierge owns Step 1 reaction decisions.
- Re-run on every turn with ``previous_mode`` and ``has_open_ticket`` context so
  ticket follow-ups stay in ``support`` while fresh bookings return to ``concierge``.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from .policy import (
    DEFAULT_LIMITS,
    DEFAULT_MODE,
    AgentMode,
    PolicyLimits,
    TriggerType,
)

DECISIONS_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/decisions"
DECISIONS_MODEL = "gemini-decision-2"

TransportFn = Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]]


@dataclass(frozen=True)
class RouteDecision:
    mode: AgentMode
    confidence: float
    source: str  # "decisions_api" | "proactive_default" | "fallback_default"
    allergy_or_safety: bool = False
    signals: dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    latency_ms: int = 0


def _build_questions() -> dict[str, Any]:
    """Return the 3 isolated Decisions API questions (no reaction question)."""
    return {
        "mode": {
            "type": "choice",
            "instructions": (
                "Which GoodFoods Hearth agent mode should handle this inbound guest "
                "message FIRST? If the message mixes a complaint or safety issue with "
                "a booking request, choose support so the issue is handled first."
            ),
            "criteria": {
                "concierge": (
                    "Discovery, menu browsing, availability checks, booking/modifying/"
                    "cancelling tables, greetings, positive feedback, loyalty/promos, "
                    "or harmless hospitality notes (birthday, anniversary, quiet corner, "
                    "running a few minutes late)."
                ),
                "support": (
                    "Complaints or negative feedback (cold food, long wait, wrong order, "
                    "billing dispute, refund), severe allergy or food-safety concerns, "
                    "operational/policy edge cases (buyouts, corkage, lost-and-found), "
                    "asking for a human/manager, or short follow-ups clearly continuing "
                    "an open support ticket."
                ),
            },
        },
        "is_grievance_or_ops": {
            "type": "noul",
            "instructions": (
                "Does this guest message contain ANY complaint, negative dining "
                "feedback, billing/refund dispute, request for a human manager, or "
                "non-routine operational issue (even if mixed with a booking request)?"
            ),
            "criteria": {
                "true_description": (
                    "Reports dissatisfaction, poor food/service, billing error, refund, "
                    "lost item, private buyout/corkage policy question, or asks for a human."
                ),
                "false_description": (
                    "Routine greeting, table booking/change/cancel, menu browsing, praise, "
                    "or harmless occasion/late-arrival hospitality note."
                ),
            },
        },
        "is_allergy_or_safety": {
            "type": "noul",
            "instructions": (
                "Does this guest message raise a severe allergy, celiac/anaphylaxis, "
                "cross-contamination, or food-safety concern requiring kitchen or "
                "support staff verification?"
            ),
            "criteria": {
                "true_description": (
                    "Mentions a severe/anaphylactic allergy, celiac cross-contamination, "
                    "allergic reaction, unsafe dish concern, or asks to alert the kitchen "
                    "about an allergy."
                ),
                "false_description": (
                    "No allergy or food-safety concern, or only general vegetarian/spice/"
                    "taste preference without safety risk."
                ),
            },
        },
    }


def _default_transport(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout: float,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _format_router_input(
    user_message: str,
    *,
    previous_mode: AgentMode | None = None,
    has_open_ticket: bool = False,
    last_assistant_message: str | None = None,
) -> str:
    """Compact structured context containing only fields the router needs."""
    parts = [
        f"previous_mode: {previous_mode or DEFAULT_MODE}",
        f"has_open_ticket: {'true' if has_open_ticket else 'false'}",
    ]
    if last_assistant_message:
        snippet = last_assistant_message.strip()[:240]
        parts.append(f"last_assistant_message: {snippet}")
    parts.append(f"guest_message: {user_message.strip()}")
    return "\n".join(parts)


class ModeRouter:
    """Routes inbound messages to ``concierge`` (default) or ``support``."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        endpoint: str = DECISIONS_ENDPOINT,
        model: str = DECISIONS_MODEL,
        limits: PolicyLimits = DEFAULT_LIMITS,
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
        self.limits = limits
        self.timeout = timeout
        self._transport = transport or _default_transport
        self._questions = _build_questions()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _combine_answers(
        self,
        answers: dict[str, Any],
        latency_ms: int,
    ) -> RouteDecision:
        mode_ans = answers.get("mode") or {}
        grievance_ans = answers.get("is_grievance_or_ops") or {}
        safety_ans = answers.get("is_allergy_or_safety") or {}

        mode_probs = mode_ans.get("probabilities") or {}
        p_support_choice = float(mode_probs.get("support", 0.0))
        p_concierge_choice = float(mode_probs.get("concierge", 0.0))
        p_grievance = float(grievance_ans.get("noul", 0.0))
        p_safety = float(safety_ans.get("noul", 0.0))

        signals = {
            "choice": mode_ans.get("choice"),
            "p_support": round(p_support_choice, 4),
            "p_concierge": round(p_concierge_choice, 4),
            "mode_confidence": round(float(mode_ans.get("confidence", 0.0)), 4),
            "p_grievance_or_ops": round(p_grievance, 4),
            "p_allergy_or_safety": round(p_safety, 4),
        }

        allergy_flagged = p_safety >= self.limits.safety_route_threshold
        grievance_flagged = p_grievance >= self.limits.grievance_route_threshold
        choice_support_flagged = (
            mode_ans.get("choice") == "support"
            and p_support_choice >= self.limits.support_route_threshold
        )

        # Conservative safety/grievance precedence: route straight to support on mixed turns.
        if allergy_flagged:
            return RouteDecision(
                mode="support",
                confidence=p_safety,
                source="decisions_api",
                allergy_or_safety=True,
                signals=signals,
                reason=f"allergy_or_safety p={p_safety:.2f} >= {self.limits.safety_route_threshold:.2f}",
                latency_ms=latency_ms,
            )
        if grievance_flagged:
            return RouteDecision(
                mode="support",
                confidence=p_grievance,
                source="decisions_api",
                allergy_or_safety=False,
                signals=signals,
                reason=f"grievance_or_ops p={p_grievance:.2f} >= {self.limits.grievance_route_threshold:.2f}",
                latency_ms=latency_ms,
            )
        if choice_support_flagged:
            return RouteDecision(
                mode="support",
                confidence=p_support_choice,
                source="decisions_api",
                allergy_or_safety=False,
                signals=signals,
                reason=f"choice=support p={p_support_choice:.2f} >= {self.limits.support_route_threshold:.2f}",
                latency_ms=latency_ms,
            )

        return RouteDecision(
            mode=DEFAULT_MODE,
            confidence=max(p_concierge_choice, 1.0 - max(p_grievance, p_safety)),
            source="decisions_api",
            allergy_or_safety=False,
            signals=signals,
            reason="default_concierge",
            latency_ms=latency_ms,
        )

    def route(
        self,
        user_message: str,
        *,
        trigger: TriggerType = TriggerType.USER_MESSAGE,
        previous_mode: AgentMode | None = None,
        has_open_ticket: bool = False,
        last_assistant_message: str | None = None,
    ) -> RouteDecision:
        """Select initial mode for a turn; always defaults to ``concierge`` on failure."""
        if trigger != TriggerType.USER_MESSAGE:
            return RouteDecision(
                mode=DEFAULT_MODE,
                confidence=1.0,
                source="proactive_default",
                reason=f"proactive_trigger={trigger.value}",
            )

        if not user_message or not user_message.strip():
            return RouteDecision(
                mode=DEFAULT_MODE,
                confidence=1.0,
                source="fallback_default",
                reason="empty_message",
            )

        if not self.configured and self._transport is _default_transport:
            return RouteDecision(
                mode=DEFAULT_MODE,
                confidence=0.0,
                source="fallback_default",
                reason="decisions_api_key_missing",
            )

        payload = {
            "model": self.model,
            "input": _format_router_input(
                user_message,
                previous_mode=previous_mode,
                has_open_ticket=has_open_ticket,
                last_assistant_message=last_assistant_message,
            ),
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
                return RouteDecision(
                    mode=DEFAULT_MODE,
                    confidence=0.0,
                    source="fallback_default",
                    reason="missing_answers_field",
                    latency_ms=latency_ms,
                )
            return self._combine_answers(answers, latency_ms)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, KeyError, ValueError) as exc:
            latency_ms = int((time.monotonic() - t0) * 1000)
            return RouteDecision(
                mode=DEFAULT_MODE,
                confidence=0.0,
                source="fallback_default",
                reason=f"router_error:{type(exc).__name__}",
                latency_ms=latency_ms,
            )
