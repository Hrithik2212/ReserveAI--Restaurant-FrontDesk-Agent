"""Pure URL helpers for Google AI Studio (Gemini) and Vertex AI express endpoints.

Stdlib-only so callers can classify and normalize URLs safely without loading
any HTTP client or SDK.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from providers.base import base_url_hostname

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
VERTEX_EXPRESS_BASE_URL = "https://aiplatform.googleapis.com/v1beta1/publishers/google"

_GEMINI_STUDIO_HOST = "generativelanguage.googleapis.com"
_VERTEX_EXPRESS_HOST = "aiplatform.googleapis.com"
_API_VERSION_SEGMENT = re.compile(r"^v\d+(?:alpha|beta)?\d*$", re.IGNORECASE)


def is_gemini_studio_base_url(base_url: Any) -> bool:
    """True only for the exact Google AI Studio hostname."""
    return base_url_hostname(base_url) == _GEMINI_STUDIO_HOST


def is_vertex_express_base_url(base_url: Any) -> bool:
    """True for Vertex AI express/native hosts (excluding ``/endpoints/`` OpenAPI URLs)."""
    normalized = str(base_url or "").strip().lower()
    host = base_url_hostname(normalized)
    vertex = host == _VERTEX_EXPRESS_HOST or host.endswith(f"-{_VERTEX_EXPRESS_HOST}")
    return vertex and "/endpoints/" not in normalized


def normalize_gemini_base_url(base_url: Optional[str]) -> str:
    """Ensure a Gemini native base URL carries its API version segment.

    - Trailing slashes and an ``/openai`` suffix are stripped.
    - Empty input returns ``DEFAULT_GEMINI_BASE_URL``.
    - Vertex express bases are completed to ``.../publishers/google``.
    - Existing version segments (``v1``, ``v1beta``, ``v1alpha``, ...) are preserved;
      otherwise ``/v1beta`` is appended.
    """
    trimmed = str(base_url or "").strip().rstrip("/")
    trimmed = re.sub(r"/openai\Z", "", trimmed, flags=re.IGNORECASE).rstrip("/")
    if not trimmed:
        return DEFAULT_GEMINI_BASE_URL
    if is_vertex_express_base_url(trimmed):
        if trimmed.lower().endswith("/publishers/google"):
            return trimmed
        if "/projects/" not in trimmed.lower() and not _API_VERSION_SEGMENT.match(
            trimmed.rsplit("/", 1)[-1]
        ):
            trimmed = f"{trimmed}/v1beta1"
        return f"{trimmed}/publishers/google"
    if _API_VERSION_SEGMENT.match(trimmed.rsplit("/", 1)[-1]):
        return trimmed
    return f"{trimmed}/v1beta"


def is_native_gemini_base_url(base_url: Any) -> bool:
    """True when ``base_url`` speaks Gemini's native REST API (not ``/openai``)."""
    normalized = str(base_url or "").strip().rstrip("/").lower()
    if not normalized or normalized.endswith("/openai"):
        return False
    return is_gemini_studio_base_url(base_url) or is_vertex_express_base_url(base_url)


def is_gemini_openai_compat_base_url(base_url: Any) -> bool:
    """True for Google AI Studio's OpenAI-compatible ``.../openai`` subpath."""
    normalized = str(base_url or "").strip().rstrip("/").lower()
    return (
        bool(normalized)
        and is_gemini_studio_base_url(base_url)
        and normalized.endswith("/openai")
    )


def gemini_accepts_parameters_json_schema(base_url: str) -> bool:
    """``FunctionDeclaration.parametersJsonSchema`` is available on ``v1beta``."""
    return str(base_url or "").strip().rstrip("/").lower().endswith("/v1beta")
