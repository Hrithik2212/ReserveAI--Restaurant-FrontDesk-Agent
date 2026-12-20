"""Google Gemini AI provider profile.

Supports both:
- OpenAI-compatible endpoint (default): ``https://generativelanguage.googleapis.com/v1beta/openai``
- Native Gemini REST endpoint: ``https://generativelanguage.googleapis.com/v1beta``
  (or Vertex AI express-mode bases on ``aiplatform.googleapis.com``)

Selected automatically from ``GEMINI_BASE_URL`` / ``base_url``.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from typing import Any

from providers import register_provider
from providers.base import OMIT_TEMPERATURE, ProviderProfile

from .family import (
    build_gemini_thinking_config,
    gemini_requires_tool_call_ids,
    gemini_sampling_deprecated,
    snake_case_gemini_thinking_config,
)
from .urls import (
    DEFAULT_GEMINI_OPENAI_BASE_URL,
    is_native_gemini_base_url,
    normalize_gemini_base_url,
)

logger = logging.getLogger(__name__)


class GeminiProfile(ProviderProfile):
    """Google Gemini AI profile — dual OpenAI-compat and native REST support."""

    def api_mode_for_base_url(self, base_url: str) -> str:
        """Use native ``:generateContent`` when pointed at a non-``/openai`` Gemini host."""
        return "gemini_native" if is_native_gemini_base_url(base_url) else "chat_completions"

    def request_headers(
        self,
        *,
        base_url: str,
        model: str = "",
        api_key: str = "",
    ) -> dict[str, str]:
        """Native Gemini authenticates with ``x-goog-api-key``; ``/openai`` uses Bearer."""
        if not api_key:
            return {}
        if is_native_gemini_base_url(base_url):
            return {"x-goog-api-key": api_key}
        return {"Authorization": f"Bearer {api_key}"}

    def replays_function_thought_signature(
        self,
        *,
        model: str | None,
        base_url: str = "",
    ) -> bool:
        """Gemini 3+ requires replayed thought signatures on tool calls."""
        return bool(model) and gemini_requires_tool_call_ids(model)

    def build_extra_body(
        self,
        *,
        session_id: str | None = None,
        **context: Any,
    ) -> dict[str, Any]:
        """Emit ``google.thinking_config`` (OpenAI-compat) or ``thinking_config`` (native)."""
        model = str(context.get("model") or "")
        raw = build_gemini_thinking_config(model, context.get("reasoning_config"))
        if not raw:
            return {}
        base_url = str(context.get("base_url") or self.base_url)
        if is_native_gemini_base_url(base_url):
            return {"thinking_config": raw}
        snake = snake_case_gemini_thinking_config(raw)
        return {"google": {"thinking_config": snake}} if snake else {}

    def build_api_kwargs_extras(
        self,
        *,
        reasoning_config: dict[str, Any] | None = None,
        **context: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Omit deprecated sampling parameters on Gemini 3.6+."""
        model = str(context.get("model") or "")
        top_level: dict[str, Any] = {}
        if model and gemini_sampling_deprecated(model):
            top_level["temperature"] = OMIT_TEMPERATURE
        return {}, top_level

    def fetch_models(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 8.0,
    ) -> list[str] | None:
        """List Gemini models via native ``/models`` or OpenAI-compat ``/openai/models``."""
        effective_base = (base_url or self.base_url or "").strip()
        if not is_native_gemini_base_url(effective_base):
            return super().fetch_models(
                api_key=api_key,
                base_url=effective_base,
                timeout=timeout,
            )

        normalized = normalize_gemini_base_url(effective_base)
        url = f"{normalized}/models"
        headers = {"Accept": "application/json", "User-Agent": "goodfoods-providers/1.0"}
        if api_key:
            headers["x-goog-api-key"] = api_key
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            logger.debug("fetch_models(gemini): %s", exc)
            return None

        ids: list[str] = []
        seen: set[str] = set()
        for item in data.get("models", []) if isinstance(data, dict) else []:
            if not isinstance(item, dict):
                continue
            methods = item.get("supportedGenerationMethods")
            if isinstance(methods, list) and "generateContent" not in methods:
                continue
            raw_name = str(item.get("name") or "").strip()
            mid = raw_name.removeprefix("models/")
            if mid and mid not in seen:
                seen.add(mid)
                ids.append(mid)
        return ids


gemini = GeminiProfile(
    name="gemini",
    aliases=("google", "google-gemini", "google-ai-studio", "gemini-ai"),
    display_name="Google Gemini",
    description="Google Gemini AI via AI Studio (OpenAI-compat /v1beta/openai or native /v1beta)",
    signup_url="https://aistudio.google.com/apikey",
    env_vars=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    base_url_env_var="GEMINI_BASE_URL",
    base_url=DEFAULT_GEMINI_OPENAI_BASE_URL,
    default_model="gemma-4-26b-a4b-it",
    default_aux_model="gemma-4-26b-a4b-it",
    hostnames=("generativelanguage.googleapis.com", "aiplatform.googleapis.com"),
    supports_vision=True,
    replays_tool_call_signatures=True,
    fallback_models=(
        "gemma-4-26b-a4b-it",
        "gemma-4-31b-it",
        "gemini-helium",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
    ),
)

register_provider(gemini)
