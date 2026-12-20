"""Declarative ProviderProfile base dataclass and URL helpers.

Each inference provider is described once as a ``ProviderProfile``. The LLM
client reads endpoints, headers, message preprocessing, extra_body fields,
reasoning rules, and model listing directly from the active profile instead of
branching on provider names. Stdlib-only.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Mapping
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Sentinel for "omit temperature completely" (for models/providers that manage or
# deprecate sampling parameters).
OMIT_TEMPERATURE = object()

_DEFAULT_USER_AGENT = "goodfoods-providers/1.0"


def base_url_hostname(base_url: Any) -> str:
    """Return the lowercased URL hostname without a trailing dot, or ``""``.

    Uses ``urlparse`` so lookalikes such as ``api.groq.com.evil.example`` never
    match a host check.
    """
    raw = str(base_url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw if raw.startswith("//") or "://" in raw else f"//{raw}")
        return (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def base_url_host_matches(base_url: Any, claimed_host: str) -> bool:
    """True when ``base_url``'s hostname equals or is a subdomain of ``claimed_host``."""
    host = base_url_hostname(base_url)
    claimed = str(claimed_host or "").strip().lower().rstrip(".")
    return bool(host and claimed) and (host == claimed or host.endswith("." + claimed))


def normalize_finish_reason(reason: Any) -> str:
    """Fold provider-specific finish reasons (e.g. Gemini uppercase) to OpenAI contract."""
    if reason is None:
        return "stop"
    if isinstance(reason, int):
        return str(reason)
    text = str(reason).strip()
    if not text:
        return "stop"
    mapping = {
        "STOP": "stop",
        "MAX_TOKENS": "length",
        "SAFETY": "content_filter",
        "RECITATION": "content_filter",
        "BLOCKLIST": "content_filter",
        "PROHIBITED_CONTENT": "content_filter",
        "SPII": "content_filter",
        "MALFORMED_FUNCTION_CALL": "stop",
    }
    upper = text.upper()
    return mapping.get(upper, text.lower())


def extract_model_ids(payload: Any) -> list[str]:
    """Extract model ID strings from standard OpenAI ``/models`` JSON payloads."""
    items = payload if isinstance(payload, list) else (payload.get("data", []) if isinstance(payload, dict) else [])
    ids: list[str] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, str):
            mid = item.strip()
        elif isinstance(item, dict):
            mid = str(item.get("id") or item.get("name") or "").strip()
        else:
            continue
        if mid and mid not in seen:
            seen.add(mid)
            ids.append(mid)
    return ids


@dataclass
class ProviderProfile:
    """Declarative description of an inference provider."""

    # ── Identity ──────────────────────────────────────────────
    name: str
    api_mode: str = "chat_completions"  # "chat_completions" | "gemini_native"
    aliases: tuple[str, ...] = ()

    # ── Human-readable metadata ───────────────────────────────
    display_name: str = ""
    description: str = ""
    signup_url: str = ""

    # ── Auth & endpoints ──────────────────────────────────────
    env_vars: tuple[str, ...] = ()
    base_url: str = ""
    models_url: str = ""
    base_url_env_var: str = ""
    auth_type: str = "api_key"
    supports_model_listing: bool = True
    hostnames: tuple[str, ...] = ()
    hostname: str = ""

    # ── Defaults & capabilities ───────────────────────────────
    default_model: str = ""
    default_aux_model: str = ""
    fallback_models: tuple[str, ...] = ()
    default_headers: dict[str, str] = field(default_factory=dict)
    fixed_temperature: Any = None
    default_max_tokens: int | None = None
    supports_vision: bool = False
    supports_vision_tool_messages: bool = True
    supports_prompt_cache_key: bool = False
    replays_tool_call_signatures: bool = False
    aggregator: bool = False

    # ── Resolution helpers ────────────────────────────────────

    def get_hostname(self) -> str:
        """Return the base hostname for URL-based provider detection."""
        if self.hostname:
            return self.hostname
        if self.base_url:
            return base_url_hostname(self.base_url)
        return ""

    def resolve_api_key(self, env: Mapping[str, str] | None = None) -> str | None:
        """Return the first non-empty API key configured across ``self.env_vars``."""
        source = env if env is not None else os.environ
        for var in self.env_vars:
            value = (source.get(var) or "").strip()
            if value:
                return value
        return None

    def resolve_base_url(
        self,
        override: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> str:
        """Resolve effective base URL: explicit override -> env var -> profile default."""
        if override and override.strip():
            return override.strip().rstrip("/")
        source = env if env is not None else os.environ
        if self.base_url_env_var:
            from_env = (source.get(self.base_url_env_var) or "").strip()
            if from_env:
                return from_env.rstrip("/")
        return (self.base_url or "").strip().rstrip("/")

    def api_mode_for_base_url(self, base_url: str) -> str:
        """Return the wire protocol for ``base_url`` (default: ``self.api_mode``)."""
        return self.api_mode

    # ── Request/response hooks ────────────────────────────────

    def prepare_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Provider-specific message preprocessing. Default: pass-through."""
        return messages

    def build_extra_body(
        self,
        *,
        session_id: str | None = None,
        **context: Any,
    ) -> dict[str, Any]:
        """Provider-specific ``extra_body`` fields merged into the request payload."""
        return {}

    def default_reasoning_config(self, model: str | None = None) -> dict[str, Any] | None:
        """Default reasoning config when caller leaves it unset. None omits it."""
        return None

    def build_api_kwargs_extras(
        self,
        *,
        reasoning_config: dict[str, Any] | None = None,
        **context: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return ``(extra_body_additions, top_level_kwargs)`` for this provider."""
        return {}, {}

    def supported_reasoning_efforts(
        self, model: str | None
    ) -> tuple[str, ...] | None:
        """Tri-state reasoning effort vocabulary: ``None`` (undeclared), ``()`` (none), or tuple."""
        return None

    def get_max_tokens(self, model: str | None) -> int | None:
        """Return the default max_tokens cap for ``model``."""
        return self.default_max_tokens

    def request_headers(
        self,
        *,
        base_url: str,
        model: str = "",
        api_key: str = "",
    ) -> dict[str, str]:
        """Return per-request headers (including auth header when overridden)."""
        return {}

    def replays_function_thought_signature(
        self,
        *,
        model: str | None,
        base_url: str = "",
    ) -> bool:
        """True when replayed tool calls should keep Gemini ``thought_signature`` / ``extra_content``."""
        return False

    def invalidate_catalog_cache(self) -> None:
        """Drop any in-process model catalog cache."""

    def fetch_models(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 8.0,
    ) -> list[str] | None:
        """Fetch live model IDs from ``{base_url}/models`` or ``self.models_url``.

        Resolution order:
        1. ``base_url + "/models"`` when caller passed a custom ``base_url``
           that differs from ``self.base_url``.
        2. ``self.models_url`` if configured.
        3. ``self.base_url + "/models"``.

        Returns ``None`` on failure or when listing is unsupported/unconfigured.
        """
        if not self.supports_model_listing:
            return None
        caller_base = (base_url or "").strip()
        effective_base = caller_base or self.base_url
        custom_base = bool(caller_base) and (
            caller_base.rstrip("/") != (self.base_url or "").rstrip("/")
        )
        if custom_base:
            url = caller_base.rstrip("/") + "/models"
        else:
            url = (self.models_url or "").strip()
            if not url:
                if not effective_base:
                    return None
                url = effective_base.rstrip("/") + "/models"

        req = urllib.request.Request(url)
        if api_key:
            req.add_header("Authorization", f"Bearer {api_key}")
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", _DEFAULT_USER_AGENT)
        for k, v in self.default_headers.items():
            req.add_header(k, v)

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return extract_model_ids(data)
        except Exception as exc:
            logger.debug("fetch_models(%s): %s", self.name, exc)
            return None
