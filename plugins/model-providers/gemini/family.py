"""Gemini model-family rules: versioning, thinking config, sampling, and output headroom."""

from __future__ import annotations

import re
from typing import Any, Optional

from providers.reasoning import (
    GEMINI4_THINKING_LEVELS,
    bare_gemini_model_id,
    clamp_effort,
    gemini_top_thinking_level,
)

# Published max output-token ceiling for current Gemini text models.
GEMINI_DEFAULT_MAX_OUTPUT_TOKENS = 65535

_HIGH_EFFORTS = {"high", "xhigh", "max", "ultra", "persistent"}

# Post-Gemini-4 launches that omit the "-4" generation digit in their canonical ID.
_UNVERSIONED_GEMINI4_MODELS: tuple[str, ...] = ("gemini-helium",)
# Gemini 4+ models whose thinkingLevel floor is "minimal".
_GEMINI4_MINIMAL_MODELS: tuple[str, ...] = ("gemini-helium", "gemini-4-helium")
_GEMINI4_MINIMAL_THINKING_LEVELS: tuple[str, ...] = ("minimal", *GEMINI4_THINKING_LEVELS)

# (camelCase key, snake_case alias, accepted types, normalizer)
_THINKING_KEYS = (
    ("thinkingBudget", "thinking_budget", (int, float), int),
    ("includeThoughts", "include_thoughts", bool, lambda v: v),
    ("thinkingLevel", "thinking_level", str, lambda v: v.strip().lower()),
)


def gemini_version(model: str) -> tuple[int, int]:
    """Return ``(major, minor)`` for a Gemini model ID, or ``(0, 0)`` if non-Gemini/unversioned."""
    bare = bare_gemini_model_id(model).lower()
    if bare.startswith(_UNVERSIONED_GEMINI4_MODELS):
        return (4, 0)
    match = re.match(r"gemini-(\d+)(?:\.(\d+))?", bare)
    return (int(match.group(1)), int(match.group(2) or 0)) if match else (0, 0)


def gemini_requires_tool_call_ids(model: str) -> bool:
    """Gemini 3+ needs explicit ``functionCall`` / ``functionResponse`` IDs."""
    return gemini_version(model) >= (3, 0)


def gemini_uses_thinking_level(model: str) -> bool:
    """Gemini 3+ and ``gemini-*-latest`` aliases steer thinking via ``thinkingLevel``."""
    bare = bare_gemini_model_id(model).lower()
    return (bare.startswith("gemini-") and bare.endswith("-latest")) or gemini_version(bare) >= (3, 0)


def gemini_sampling_deprecated(model: str) -> bool:
    """Gemini 3.6+ (including Gemini 4) ignores/deprecates ``temperature`` / ``top_p`` / ``top_k``."""
    return gemini_version(model) >= (3, 6)


def normalize_gemini_thinking_config(config: Any) -> Optional[dict[str, Any]]:
    """Normalize a camelCase or snake_case Gemini thinking config dict to camelCase."""
    if not isinstance(config, dict):
        return None
    values = {key: config.get(key, config.get(alias)) for key, alias, _, _ in _THINKING_KEYS}
    normalized = {
        key: norm(values[key])
        for key, _, types, norm in _THINKING_KEYS
        if isinstance(values[key], types)
        and (bool(values[key].strip()) if isinstance(values[key], str) else True)
    }
    return normalized or None


def thinking_requests_output_headroom(thinking_config: Any) -> bool:
    """True when Gemini will spend output tokens on thinking (billing against ``maxOutputTokens``)."""
    normalized = normalize_gemini_thinking_config(thinking_config) or {}
    if normalized.get("includeThoughts") is False:
        return False
    budget = normalized.get("thinkingBudget")
    has_level = "thinkingLevel" in normalized
    return bool(normalized) and not (isinstance(budget, int) and budget <= 0 and not has_level)


def effective_gemini_max_output_tokens(
    max_tokens: Optional[int],
    thinking_config: Any,
) -> int:
    """Return native ``maxOutputTokens``, raising to the ceiling when unset or thinking is enabled."""
    try:
        requested = int(max_tokens) if max_tokens is not None else 0
    except (TypeError, ValueError):
        requested = 0
    if requested <= 0 or thinking_requests_output_headroom(thinking_config):
        return max(requested, GEMINI_DEFAULT_MAX_OUTPUT_TOKENS)
    return requested


def build_gemini_thinking_config(
    model: str,
    reasoning_config: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Translate generic reasoning config into native camelCase Gemini ``thinkingConfig``."""
    if not isinstance(reasoning_config, dict):
        return None
    normalized_model = bare_gemini_model_id(model).lower()
    # Non-Gemini models (e.g. Gemma/PaLM) on the same host reject thinkingConfig.
    if not normalized_model.startswith("gemini"):
        return None
    effort = str(reasoning_config.get("effort", "medium") or "medium").strip().lower()
    if gemini_version(normalized_model) >= (4, 0):
        levels = (
            _GEMINI4_MINIMAL_THINKING_LEVELS
            if normalized_model.startswith(_GEMINI4_MINIMAL_MODELS)
            else GEMINI4_THINKING_LEVELS
        )
        disabled = reasoning_config.get("enabled") is False or effort == "none"
        level = levels[0] if disabled else clamp_effort(effort, levels)
        raw: dict[str, Any] = {
            "includeThoughts": not disabled,
            "thinkingLevel": level if level in levels else "medium",
        }
        return gemini_top_thinking_level(normalized_model, reasoning_config, raw)
    if reasoning_config.get("enabled") is False or effort == "none":
        config: dict[str, Any] = {"includeThoughts": False}
        if normalized_model.startswith("gemini-2.5-"):
            config["thinkingBudget"] = 0
        elif gemini_uses_thinking_level(normalized_model):
            config["thinkingLevel"] = "low"
        return config
    thinking_config: dict[str, Any] = {"includeThoughts": True}
    if normalized_model.startswith("gemini-2.5-"):
        return thinking_config
    if effort not in {"minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"}:
        effort = "medium"
    if gemini_uses_thinking_level(normalized_model):
        if "pro" in normalized_model:
            thinking_config["thinkingLevel"] = "high" if effort in _HIGH_EFFORTS else "low"
        else:
            thinking_config["thinkingLevel"] = (
                "low"
                if effort in {"minimal", "low"}
                else "high"
                if effort in _HIGH_EFFORTS
                else "medium"
            )
    return thinking_config


def snake_case_gemini_thinking_config(config: dict[str, Any] | None) -> dict[str, Any] | None:
    """Convert Gemini ``thinkingConfig`` keys to OpenAI-compatible snake_case field names."""
    if not isinstance(config, dict) or not config:
        return None
    translated: dict[str, Any] = {}
    include = config.get("includeThoughts", config.get("include_thoughts"))
    level = config.get("thinkingLevel", config.get("thinking_level"))
    budget = config.get("thinkingBudget", config.get("thinking_budget"))
    if isinstance(include, bool):
        translated["include_thoughts"] = include
    if isinstance(level, str) and level.strip():
        translated["thinking_level"] = level.strip().lower()
    if isinstance(budget, (int, float)):
        translated["thinking_budget"] = int(budget)
    return translated or None
