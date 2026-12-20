"""Deterministic dual-mode turn orchestrator (from scratch — no LangChain).

Plugs into **any** tool registry + executor callback so the dedicated tools
implementation can slot straight in without changing prompt/policy logic.

Enforces in code:
- Decisions API routing every turn (defaulting to ``concierge``)
- Hard per-mode tool allowlist (``MODE_TOOL_ALLOWLIST``)
- Step 1 reaction guidance (Concierge only, max 1/turn, blocked when
  ``emoji_affinity == 0.0`` or on allergy/safety/proactive turns; step ordering
  is prompt-driven via ``concierge.md``)
- Bounded mid-turn ``switch_mode`` handoff (max 1 switch/turn, swaps system
  prompt + tool allowlist + attaches ``HandoffEnvelope``)
- Two-stage output humanization with fact preservation
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from agent.compat import coerce_ist_iso, uniquify_tool_call_ids

from .context import (
    HandoffEnvelope,
    PeerCardContext,
    SessionStateContext,
    TurnEnvelope,
    build_messages,
)
from .humanizer import HumanizedOutput, humanize_reply
from .policy import (
    CONTROL_TOOL_SCHEMAS,
    DEFAULT_LIMITS,
    REACTION_KEYS,
    AgentMode,
    PolicyLimits,
    TriggerType,
    effective_emoji_affinity,
    filter_tool_schemas,
    is_tool_allowed,
    is_valid_emoji,
    validate_mode,
)
from .router import ModeRouter, RouteDecision

ToolExecutor = Callable[[str, dict[str, Any]], dict[str, Any]]
ReactionSink = Callable[[str, str, str], None]  # (reaction_key, emoji, reason)


@dataclass
class PolicyEvent:
    kind: str  # "policy_block" | "mode_switch" | "reaction"
    mode: AgentMode
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class TurnResult:
    final_mode: AgentMode
    route: RouteDecision
    output: HumanizedOutput
    reaction: dict[str, str] | None = None
    mode_switches: list[dict[str, Any]] = field(default_factory=list)
    tool_trace: list[dict[str, Any]] = field(default_factory=list)
    policy_events: list[PolicyEvent] = field(default_factory=list)
    hit_step_cap: bool = False
    user_timestamp: str = ""
    assistant_timestamp: str = ""
    turn_messages: list[dict[str, Any]] = field(default_factory=list)
    card_hints: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: int = 0


class PolicyOrchestrator:
    """Runs a single bounded, deterministic turn over pluggable tools."""

    def __init__(
        self,
        *,
        llm_client: Any,
        router: ModeRouter | None = None,
        tool_schemas: list[dict[str, Any]] | None = None,
        tool_executor: ToolExecutor | None = None,
        reaction_sink: ReactionSink | None = None,
        humanizer_llm: Any = None,
        limits: PolicyLimits = DEFAULT_LIMITS,
    ):
        self.llm = llm_client
        self.router = router or ModeRouter(limits=limits)
        self.tool_executor = tool_executor
        self.reaction_sink = reaction_sink
        self.humanizer_llm = humanizer_llm
        self.limits = limits

        # Merge caller schemas with built-in control tools (dedup by function name).
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()
        for schema in [*(tool_schemas or []), *CONTROL_TOOL_SCHEMAS]:
            name = (schema.get("function") or {}).get("name") or schema.get("name")
            if name and name not in seen:
                seen.add(name)
                merged.append(schema)
        self.all_tool_schemas = merged

    def _exec_external_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if self.tool_executor is None:
            return {"error": f"Tool executor not wired for {name}"}
        try:
            res = self.tool_executor(name, args)
            return res if isinstance(res, dict) else {"result": res}
        except TypeError as exc:
            return {"error": f"Bad arguments for {name}: {exc}"}
        except Exception as exc:
            return {"error": f"Tool failure in {name}: {type(exc).__name__}: {exc}"}

    def run_turn(
        self,
        user_text: str,
        *,
        history: list[dict[str, Any]] | None = None,
        peer_card: PeerCardContext | None = None,
        session_state: SessionStateContext | None = None,
        envelope: TurnEnvelope | None = None,
        previous_mode: AgentMode | None = None,
        rolling_summary: str = "",
        user_timestamp: str | None = None,
    ) -> TurnResult:
        t0 = time.monotonic()
        env = envelope or TurnEnvelope()
        user_ts = coerce_ist_iso(user_timestamp or env.now_ist)
        has_open_ticket = bool(session_state and session_state.open_tickets)

        last_assistant = None
        if history:
            for m in reversed(history):
                if m.get("role") == "assistant" and m.get("content"):
                    last_assistant = str(m["content"])
                    break

        route = self.router.route(
            user_text,
            trigger=env.trigger,
            previous_mode=previous_mode,
            has_open_ticket=has_open_ticket,
            last_assistant_message=last_assistant,
        )
        active_mode: AgentMode = route.mode
        allergy_or_safety = env.allergy_or_safety or route.allergy_or_safety
        env = TurnEnvelope(
            channel=env.channel,
            trigger=env.trigger,
            now_ist=env.now_ist,
            allergy_or_safety=allergy_or_safety,
            trigger_payload=env.trigger_payload,
        )

        # Keep clean turn history separate from L1/L2-L4 system layers.
        turn_history: list[dict[str, Any]] = [
            dict(m) for m in (history or []) if m.get("role") != "system"
        ]
        # Track existing tool-call IDs so newly generated calls never collide across turns/models.
        taken_call_ids: set[str] = {
            str(tc.get("id"))
            for m in turn_history
            if m.get("role") == "assistant"
            for tc in (m.get("tool_calls") or [])
            if isinstance(tc, dict) and tc.get("id")
        }
        system_trigger_msg: dict[str, str] | None = None
        if env.trigger == TriggerType.USER_MESSAGE:
            if user_text:
                turn_history.append(
                    {"role": "user", "content": user_text, "timestamp": user_ts}
                )
        elif user_text:
            # Proactive triggers are injected as transient role="system" instructions
            # so they never masquerade as a guest-written message in history.
            system_trigger_msg = {"role": "system", "content": user_text}

        handoff: HandoffEnvelope | None = None
        reactions_used = 0
        switches_used = 0
        reaction_record: dict[str, str] | None = None
        mode_switches: list[dict[str, Any]] = []
        tool_trace: list[dict[str, Any]] = []
        policy_events: list[PolicyEvent] = []
        turn_messages: list[dict[str, Any]] = []
        card_hints: list[dict[str, Any]] = []
        failed_call_counts: dict[tuple[str, str], int] = {}

        raw_affinity = peer_card.emoji_affinity if peer_card else 0.35

        def _finalize_reply(draft: str, *, hit_step_cap: bool = False) -> TurnResult:
            output = humanize_reply(
                draft,
                mode=active_mode,
                channel=env.channel,
                emoji_affinity=raw_affinity,
                allergy_or_safety=allergy_or_safety,
                llm_client=self.humanizer_llm,
                limits=self.limits,
            )
            assistant_ts = coerce_ist_iso()
            final_msg: dict[str, Any] = {
                "role": "assistant",
                "content": output.text,
                "timestamp": assistant_ts,
            }
            turn_history.append(final_msg)
            turn_messages.append(final_msg)
            return TurnResult(
                final_mode=active_mode,
                route=route,
                output=output,
                reaction=reaction_record,
                mode_switches=mode_switches,
                tool_trace=tool_trace,
                policy_events=policy_events,
                hit_step_cap=hit_step_cap,
                user_timestamp=user_ts,
                assistant_timestamp=assistant_ts,
                turn_messages=turn_messages,
                card_hints=card_hints,
                latency_ms=int((time.monotonic() - t0) * 1000),
            )

        for _ in range(self.limits.max_steps):
            messages = build_messages(
                mode=active_mode,
                history=turn_history,
                peer_card=peer_card,
                session_state=session_state,
                envelope=env,
                rolling_summary=rolling_summary,
                handoff=handoff,
                limits=self.limits,
            )
            if system_trigger_msg is not None:
                messages.append(system_trigger_msg)
            allowed_tools = filter_tool_schemas(self.all_tool_schemas, active_mode)
            msg = self.llm.chat(messages, allowed_tools)
            calls = msg.get("tool_calls") or []

            if not calls:
                draft = str(msg.get("content") or "").strip()
                return _finalize_reply(draft, hit_step_cap=False)

            # Uniquify tool-call IDs across prior turns & model swaps before appending.
            unique_calls = uniquify_tool_call_ids(calls, taken=taken_call_ids)
            for tc in unique_calls:
                if tc.get("id"):
                    taken_call_ids.add(str(tc["id"]))
            assistant_tool_msg: dict[str, Any] = {
                "role": "assistant",
                "content": msg.get("content"),
                "tool_calls": unique_calls,
                "timestamp": coerce_ist_iso(),
            }
            turn_history.append(assistant_tool_msg)
            turn_messages.append(assistant_tool_msg)

            repeated_failures_in_step = 0
            for call in unique_calls:
                fn = call.get("function") or {}
                name = str(fn.get("name") or "")
                raw_args = fn.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except (json.JSONDecodeError, TypeError):
                    args = {}
                call_sig = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))

                # Hard gate 1: mode-scoped tool allowlist
                if not is_tool_allowed(active_mode, name):
                    result = {
                        "blocked": True,
                        "error": (
                            f"Tool '{name}' is not allowed in '{active_mode}' mode. "
                            "Use switch_mode if this requires the other mode."
                        ),
                    }
                    policy_events.append(
                        PolicyEvent(
                            kind="policy_block",
                            mode=active_mode,
                            detail={"tool": name, "reason": "not_in_allowlist"},
                        )
                    )

                # Hard gate 2: Step 1 reaction tool
                elif name == "react_with_emoji":
                    eff_aff = effective_emoji_affinity(
                        active_mode,
                        raw_affinity,
                        allergy_or_safety=allergy_or_safety,
                    )
                    raw_emoji = str(args.get("emoji") or "").strip()
                    raw_rkey = str(args.get("reaction_key") or "").strip()
                    reason = str(args.get("reason") or "")
                    if env.trigger != TriggerType.USER_MESSAGE:
                        result = {"reacted": False, "error": "Cannot react on proactive trigger"}
                        policy_events.append(
                            PolicyEvent("policy_block", active_mode, {"tool": name, "reason": "proactive_trigger"})
                        )
                    elif eff_aff <= 0.0:
                        result = {"reacted": False, "error": "Reactions disabled (emoji_affinity=0.0 or safety flag)"}
                        policy_events.append(
                            PolicyEvent("policy_block", active_mode, {"tool": name, "reason": "affinity_zero_or_safety"})
                        )
                    elif reactions_used >= self.limits.max_reactions_per_turn:
                        result = {
                            "reacted": False,
                            "error": (
                                "Reaction limit reached for this turn. Do NOT call "
                                "react_with_emoji again — proceed directly with your answer "
                                "or next needed tool."
                            ),
                        }
                        policy_events.append(
                            PolicyEvent("policy_block", active_mode, {"tool": name, "reason": "reaction_cap"})
                        )
                    else:
                        candidate = raw_emoji or raw_rkey
                        rkey = ""
                        emoji = ""
                        if not candidate:
                            result = {"reacted": False, "error": "Missing 'emoji' argument. Pass a single Unicode emoji."}
                        elif candidate.lower() in REACTION_KEYS:
                            rkey = candidate.lower()
                            emoji = REACTION_KEYS[rkey]
                        elif is_valid_emoji(candidate):
                            rkey = raw_rkey.lower() if (raw_rkey and raw_rkey.lower() in REACTION_KEYS) else "custom"
                            emoji = candidate
                        else:
                            result = {
                                "reacted": False,
                                "error": f"Invalid emoji '{candidate}'. Pass a single Unicode emoji.",
                            }

                        if emoji:
                            reactions_used += 1
                            reaction_record = {"reaction_key": rkey, "emoji": emoji, "reason": reason}
                            if self.reaction_sink is not None:
                                self.reaction_sink(rkey, emoji, reason)
                            result = {"reacted": True, "reaction_key": rkey, "emoji": emoji}
                            policy_events.append(
                                PolicyEvent("reaction", active_mode, reaction_record)
                            )

                # Hard gate 3: bounded mid-turn mode override
                elif name == "switch_mode":
                    target = validate_mode(args.get("target_mode"))
                    reason = str(args.get("reason") or "")
                    completed = list(args.get("completed_categories") or [])
                    pending = list(args.get("pending_categories") or [])
                    if target == active_mode:
                        result = {"switched": False, "error": f"Already in '{active_mode}' mode"}
                    elif switches_used >= self.limits.max_mode_switches:
                        result = {
                            "switched": False,
                            "error": (
                                f"Mode switch cap ({self.limits.max_mode_switches}) reached "
                                "for this turn. Finish current-mode items and ask the guest "
                                "before switching again next turn."
                            ),
                        }
                        policy_events.append(
                            PolicyEvent("policy_block", active_mode, {"tool": name, "reason": "switch_cap"})
                        )
                    else:
                        prev = active_mode
                        active_mode = target
                        switches_used += 1
                        handoff = HandoffEnvelope(
                            from_mode=prev,
                            to_mode=target,
                            reason=reason,
                            completed_categories=completed,
                            pending_categories=pending,
                        )
                        switch_info = {
                            "from_mode": prev,
                            "to_mode": target,
                            "reason": reason,
                            "completed_categories": completed,
                            "pending_categories": pending,
                        }
                        mode_switches.append(switch_info)
                        policy_events.append(
                            PolicyEvent("mode_switch", active_mode, switch_info)
                        )
                        result = {
                            "switched": True,
                            "active_mode": active_mode,
                            "pending_categories": pending,
                        }

                # Normal domain tool execution
                else:
                    result = self._exec_external_tool(name, args)
                    if isinstance(result, dict) and result.get("ok") and isinstance(result.get("card_hint"), dict):
                        card_hints.append(result["card_hint"])

                failed = isinstance(result, dict) and (
                    result.get("blocked") is True
                    or result.get("reacted") is False
                    or result.get("switched") is False
                    or result.get("ok") is False
                    or bool(result.get("error"))
                )
                if failed:
                    failed_call_counts[call_sig] = failed_call_counts.get(call_sig, 0) + 1
                    if failed_call_counts[call_sig] >= 2:
                        repeated_failures_in_step += 1

                tool_trace.append(
                    {"mode": active_mode, "tool": name, "args": args, "result": result}
                )
                # Strip UI-only card_hint before feeding the tool output back to the LLM
                # so models never echo raw card JSON into guest-facing text bubbles.
                llm_result = (
                    {k: v for k, v in result.items() if k != "card_hint"}
                    if isinstance(result, dict) and "card_hint" in result
                    else result
                )
                tool_msg: dict[str, Any] = {
                    "role": "tool",
                    "tool_call_id": call.get("id", "call"),
                    "name": name,
                    "content": json.dumps(llm_result, ensure_ascii=False),
                    "timestamp": coerce_ist_iso(),
                }
                turn_history.append(tool_msg)
                turn_messages.append(tool_msg)

            # Break repeated-error loops with one tools-free synthesis attempt.
            if unique_calls and repeated_failures_in_step == len(unique_calls):
                synth_messages = build_messages(
                    mode=active_mode,
                    history=turn_history,
                    peer_card=peer_card,
                    session_state=session_state,
                    envelope=env,
                    rolling_summary=rolling_summary,
                    handoff=handoff,
                    limits=self.limits,
                )
                if system_trigger_msg is not None:
                    synth_messages.append(system_trigger_msg)
                synth_messages.append(
                    {
                        "role": "system",
                        "content": (
                            "Tool execution stopped because the same failing call was repeated. "
                            "Do NOT request any more tools; give the guest a concise, helpful "
                            "answer using only the verified tool results already in this conversation."
                        ),
                    }
                )
                try:
                    synth_msg = self.llm.chat(synth_messages, None)
                    synth_draft = str(synth_msg.get("content") or "").strip()
                except Exception:
                    synth_draft = ""
                if synth_draft:
                    return _finalize_reply(synth_draft, hit_step_cap=False)
                break

        # Graceful step-cap fallback (still humanized!)
        fallback_msg = (
            "I got partway through that — let me finish the rest in a quick follow-up. "
            "Could you confirm the main detail you want handled first?"
            if active_mode == "support"
            else "Got partway through that one — tell me which part you want me to lock in first and I'll handle the rest!"
        )
        return _finalize_reply(fallback_msg, hit_step_cap=True)
