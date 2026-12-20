"""Canonical reasoning-effort vocabulary and wire clamping.

Single source of truth for normalizing and clamping reasoning efforts onto a
provider's supported wire set without escalating cost or disabling an enabled
request. Stdlib-only.
"""

from __future__ import annotations

from typing import Optional, Sequence

# Canonical low -> high ordering for nearest-level clamping.
# "ultra" and "persistent" are internal upper tiers that no fixed-effort
# OpenAI-compatible wire accepts verbatim, so standard sets stop at "max".
EFFORT_LADDER: tuple[str, ...] = (
    "none",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
    "ultra",
    "persistent",
)

# Widest OpenAI-compatible wire vocabulary.
OPENAI_COMPAT_WIRE_EFFORTS: tuple[str, ...] = (
    "none",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
)

# OpenAI/Codex per-generation efforts used when checking OpenRouter openai/* routes.
CODEX_GPT56_EFFORTS: tuple[str, ...] = ("none", "low", "medium", "high", "xhigh", "max")
CODEX_LEGACY_EFFORTS: tuple[str, ...] = ("none", "low", "medium", "high", "xhigh")
CODEX_ASTRA_EFFORTS: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max")
_ASTRA_MODEL_IDS: frozenset[str] = frozenset({"gpt-6-astra", "gpt-6-astra-900k"})
_GPT62_MODEL_IDS: frozenset[str] = frozenset({"gpt-6.2-astra", "gpt-6.2-sol"})
_GPT63_ASTRA_MODEL_IDS: frozenset[str] = frozenset({"gpt-6.3-astra"})
_NO_DISABLE_TIER_PREFIXES: tuple[str, ...] = ("gpt-6.1-sol",)

# Gemini 4+ thinkingLevel defaults (Argon/Carbon accept low/medium/high;
# selected launches also accept xhigh).
GEMINI4_THINKING_LEVELS: tuple[str, ...] = ("low", "medium", "high")
GEMINI4_XHIGH_MODELS: tuple[str, ...] = (
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-helium",
    "gemini-4-helium",
)


def bare_gemini_model_id(model: Optional[str]) -> str:
    """Strip Gemini's provider prefix (``google/`` or ``gemini/``) from a model id."""
    name = (model or "").strip()
    for prefix in ("google/", "gemini/"):
        if name.lower().startswith(prefix):
            return name[len(prefix):].strip() or name
    return name


def gemini_top_thinking_level(
    model: Optional[str],
    reasoning_config: object,
    thinking_config: dict,
) -> dict:
    """Lift ``thinkingLevel`` to ``xhigh`` on Gemini 4+ models that support it."""
    name = bare_gemini_model_id(model).lower()
    effort = (
        str(reasoning_config.get("effort") or "").strip().lower()
        if isinstance(reasoning_config, dict)
        else ""
    )
    above_high = (
        effort in EFFORT_LADDER
        and EFFORT_LADDER.index(effort) >= EFFORT_LADDER.index("xhigh")
    )
    if (
        name.startswith(GEMINI4_XHIGH_MODELS)
        and above_high
        and thinking_config.get("thinkingLevel") == "high"
    ):
        return {**thinking_config, "thinkingLevel": "xhigh"}
    return thinking_config


def codex_supported_efforts(model: Optional[str]) -> tuple[str, ...]:
    """Return the supported effort set for OpenAI/Codex model families."""
    bare = (model or "").strip().lower().rsplit("/", 1)[-1]
    base = bare.removesuffix("-900k")
    if (
        bare in _ASTRA_MODEL_IDS
        or base in _GPT62_MODEL_IDS
        or base in _GPT63_ASTRA_MODEL_IDS
        or bare.startswith(_NO_DISABLE_TIER_PREFIXES)
    ):
        return CODEX_ASTRA_EFFORTS
    if bare.startswith(("gpt-5.6", "gpt-6-sol", "gpt-6-luna")):
        return CODEX_GPT56_EFFORTS
    return CODEX_LEGACY_EFFORTS


def clamp_effort(
    effort: Optional[str],
    supported: Optional[Sequence[str]],
    overrides: Optional[dict[str, str]] = None,
) -> Optional[str]:
    """Clamp a requested reasoning effort onto a wire's supported levels.

    - ``overrides`` is consulted first when provided.
    - Passes through unchanged when already supported, when ``supported`` is
      empty/None, or when ``effort`` is not on ``EFFORT_LADDER``.
    - Otherwise returns the nearest **weaker** supported level (never escalating
      cost), or the weakest supported level if nothing weaker exists.
    - Never degrades an enabled request to ``"none"``.
    """
    requested = str(effort or "").strip().lower()
    if not requested or not supported:
        return effort
    supported_norm = [
        lvl for lvl in (str(s).strip().lower() for s in supported) if lvl in EFFORT_LADDER
    ]
    if not supported_norm or requested in supported_norm:
        return effort
    if overrides and overrides.get(requested) in supported_norm:
        return overrides[requested]
    if requested not in EFFORT_LADDER:
        return effort
    candidates = [level for level in supported_norm if level != "none"]
    if not candidates:
        return effort
    requested_idx = EFFORT_LADDER.index(requested)
    below = [level for level in candidates if EFFORT_LADDER.index(level) < requested_idx]
    return (
        max(below, key=EFFORT_LADDER.index)
        if below
        else min(candidates, key=EFFORT_LADDER.index)
    )
