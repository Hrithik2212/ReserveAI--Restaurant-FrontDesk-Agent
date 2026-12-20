"""OpenRouter provider profile.

Supports sticky session routing, provider routing preferences, speed-tier
endpoint pins, reasoning-config passthrough (including adaptive-thinking
Anthropic models via ``verbosity``), Grok prompt-cache pinning headers,
optional ``pareto-router`` plugin settings, and cached unauthenticated model
catalog fetching.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from providers import register_provider
from providers.base import ProviderProfile
from providers.reasoning import clamp_effort, codex_supported_efforts

logger = logging.getLogger(__name__)

_CACHE: list[str] | None = None

_GROK_AGGREGATOR_MODEL_PREFIXES: tuple[str, ...] = (
    "x-ai/",
    "xai/",
    "grok-",
    "grok/",
)

# Legacy Anthropic models that still accept an explicit disable-thinking request.
# Newer Claude 4.6+ models mandate adaptive thinking and reject disable payloads.
_ANTHROPIC_REASONING_OPTIONAL_SUBSTRINGS: tuple[str, ...] = (
    "claude-3",
    "claude-opus-4-0",
    "claude-opus-4.0",
    "claude-opus-4-1",
    "claude-opus-4.1",
    "claude-sonnet-4-0",
    "claude-sonnet-4.0",
    "claude-opus-4-2025",
    "claude-sonnet-4-2025",
    "claude-opus-4-5",
    "claude-opus-4.5",
    "claude-sonnet-4-5",
    "claude-sonnet-4.5",
    "claude-haiku-4-5",
    "claude-haiku-4.5",
)


def _anthropic_reasoning_is_mandatory(model: str | None) -> bool:
    """True for Anthropic models that reject any disable-thinking form (unknown -> True)."""
    m = (model or "").lower()
    if not m.startswith(("anthropic/", "claude")) and "claude" not in m:
        return False
    return not any(sub in m for sub in _ANTHROPIC_REASONING_OPTIONAL_SUBSTRINGS)


# OpenAI speed-tier slugs mapped to OpenRouter base model + pinned endpoint tags.
_SPEED_TIER_ENDPOINTS: dict[str, tuple[str, ...]] = {
    "": ("openai", "azure", "azure/us"),
    "-fast": ("openai/fast",),
    "-flex": ("openai/flex",),
}
_SPEED_TIERED_BASES: tuple[str, ...] = ("openai/gpt-6-astra", "openai/gpt-6-astra-pro")
OPENROUTER_ENDPOINT_PINS: dict[str, tuple[str, tuple[str, ...]]] = {
    base + suffix: (base, tags)
    for base in _SPEED_TIERED_BASES
    for suffix, tags in _SPEED_TIER_ENDPOINTS.items()
}


class OpenRouterProfile(ProviderProfile):
    """OpenRouter aggregator — provider prefs, sticky routing, reasoning passthrough."""

    @staticmethod
    def _clamp_reasoning(
        cfg: dict[str, Any],
        model: str | None,
        supported_efforts: tuple[str, ...] | list[str] | None = None,
        mandatory: bool = False,
    ) -> dict[str, Any] | None:
        """Clamp ``cfg["effort"]`` against provided supported efforts or OpenAI rules."""
        effort = cfg.get("effort")
        disabled = cfg.get("enabled") is False or effort == "none"
        if not effort and not disabled:
            return cfg
        if disabled:
            no_disable = (
                (model or "").startswith("openai/")
                and "none" not in codex_supported_efforts(model)
            )
            return None if (mandatory or no_disable) else cfg
        if supported_efforts:
            clamped = clamp_effort(effort, supported_efforts)
            if clamped and clamped != effort:
                logger.debug(
                    "openrouter: clamped reasoning effort %r -> %r for %s (supported=%s)",
                    effort,
                    clamped,
                    model,
                    supported_efforts,
                )
                return {**cfg, "effort": clamped}
        return cfg

    def invalidate_catalog_cache(self) -> None:
        """Drop the cached public OpenRouter model list."""
        global _CACHE
        _CACHE = None

    def fetch_models(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 8.0,
    ) -> list[str] | None:
        """Fetch the public OpenRouter catalog (no auth required), cached per process."""
        global _CACHE
        if _CACHE is not None and not base_url:
            return list(_CACHE)
        try:
            result = super().fetch_models(
                api_key=None,
                base_url=base_url,
                timeout=timeout,
            )
        except Exception as exc:
            logger.debug("fetch_models(openrouter): %s", exc)
            return None
        if result is not None and not base_url:
            _CACHE = list(result)
        return result

    def request_headers(
        self,
        *,
        base_url: str,
        model: str = "",
        api_key: str = "",
    ) -> dict[str, str]:
        """Attach optional OpenRouter attribution headers when configured via env."""
        headers: dict[str, str] = {}
        referer = (os.environ.get("OPENROUTER_HTTP_REFERER") or "").strip()
        title = (os.environ.get("OPENROUTER_X_TITLE") or "").strip()
        if referer:
            headers["HTTP-Referer"] = referer
        if title:
            headers["X-Title"] = title
        return headers

    def build_extra_body(
        self,
        *,
        session_id: str | None = None,
        **context: Any,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if session_id:
            body["session_id"] = str(session_id)

        model = str(context.get("model") or "")
        prefs = context.get("provider_preferences")
        prefs_dict = dict(prefs) if isinstance(prefs, dict) else None
        pin = OPENROUTER_ENDPOINT_PINS.get(model)
        # Speed-tier pin owns "only" except on the base slug where explicit user "only" wins.
        if pin and not (pin[0] == model and (prefs_dict or {}).get("only")):
            prefs_dict = {**(prefs_dict or {}), "only": list(pin[1])}
        if prefs_dict:
            body["provider"] = prefs_dict

        score = context.get("openrouter_min_coding_score")
        if model == "openrouter/pareto-code" and score is not None and score != "":
            try:
                score_f = float(score)
            except (TypeError, ValueError):
                score_f = None
            if score_f is not None and 0.0 <= score_f <= 1.0:
                body["plugins"] = [{"id": "pareto-router", "min_coding_score": score_f}]

        return body

    def build_api_kwargs_extras(
        self,
        *,
        reasoning_config: dict[str, Any] | None = None,
        supports_reasoning: bool = False,
        model: str | None = None,
        session_id: str | None = None,
        **context: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Translate reasoning config, rewrite speed-tier slugs, and pin Grok cache header."""
        extra_body: dict[str, Any] = {}
        top_level: dict[str, Any] = {}

        pin = OPENROUTER_ENDPOINT_PINS.get(model or "")
        if pin and pin[0] != model:
            top_level["model"] = pin[0]

        if supports_reasoning:
            if _anthropic_reasoning_is_mandatory(model):
                cfg = reasoning_config or {}
                effort = cfg.get("effort")
                if cfg.get("enabled", True) is not False and effort and effort != "none":
                    top_level["verbosity"] = effort
            elif reasoning_config is not None:
                clamped = self._clamp_reasoning(
                    dict(reasoning_config),
                    model,
                    supported_efforts=context.get("supported_efforts"),
                    mandatory=bool(context.get("reasoning_mandatory", False)),
                )
                if clamped is not None:
                    extra_body["reasoning"] = clamped
            else:
                extra_body["reasoning"] = {"enabled": True, "effort": "medium"}

        grok_conv_id = str(context.get("cache_scope_id") or session_id or "").strip()
        if grok_conv_id and model and model.lower().startswith(_GROK_AGGREGATOR_MODEL_PREFIXES):
            top_level["extra_headers"] = {"x-grok-conv-id": grok_conv_id}

        return extra_body, top_level


openrouter = OpenRouterProfile(
    name="openrouter",
    aliases=("or",),
    display_name="OpenRouter",
    description="OpenRouter — unified API for 200+ models",
    signup_url="https://openrouter.ai/keys",
    env_vars=("OPENROUTER_API_KEY",),
    base_url_env_var="OPENROUTER_BASE_URL",
    base_url="https://openrouter.ai/api/v1",
    models_url="https://openrouter.ai/api/v1/models",
    hostnames=("openrouter.ai",),
    default_model="google/gemma-4-26b-a4b-it",
    default_aux_model="google/gemma-4-26b-a4b-it",
    supports_vision=True,
    aggregator=True,
    fallback_models=(
        "google/gemma-4-26b-a4b-it",
        "google/gemma-4-26b-a4b-it:free",
        "meta-llama/llama-3.1-8b-instruct",
        "anthropic/claude-sonnet-4.6",
        "openai/gpt-5.4",
        "deepseek/deepseek-chat",
        "google/gemini-3.8-flash",
        "google/gemini-3.7-flash",
        "qwen/qwen3-plus",
    ),
)

register_provider(openrouter)
