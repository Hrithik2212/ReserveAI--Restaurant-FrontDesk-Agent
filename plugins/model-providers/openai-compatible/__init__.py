"""OpenAI-compatible provider profile.

Covers any endpoint implementing ``/chat/completions``: Groq, Together, OpenAI,
Ollama, vLLM, llama.cpp, LM Studio, and arbitrary self-hosted gateways.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from providers import register_provider
from providers.base import ProviderProfile, base_url_host_matches
from providers.reasoning import OPENAI_COMPAT_WIRE_EFFORTS, clamp_effort


def _looks_like_ollama_endpoint(base_url: str | None) -> bool:
    """True only for explicit Ollama signatures (port 11434 or an ``ollama`` host label).

    ``think`` is Ollama-native; strict hosts (Mistral, Groq) reject it, and
    arbitrary localhost ports may be llama.cpp, vLLM, or LM Studio.
    """
    raw = (base_url or "").strip()
    if not raw:
        return False
    parsed = urlparse(raw if "://" in raw else f"//{raw}")
    try:
        if parsed.port == 11434:
            return True
    except ValueError:
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    return bool(host) and (
        host == "ollama.com"
        or host.endswith(".ollama.com")
        or "ollama" in host.split(".")
    )


def _always_thinks(model: str | None) -> bool:
    """Models that reject ``reasoning_effort: "none"`` over OpenAI-compatible hosts."""
    bare = str(model or "").strip().lower().rsplit("/", 1)[-1]
    return bare in {"minimax-m4", "minimax-m3.1-flash"}


class OpenAICompatibleProfile(ProviderProfile):
    """Generic OpenAI-compatible profile with Ollama and Groq wire safeguards."""

    def supported_reasoning_efforts(self, model: str | None) -> tuple[str, ...]:
        """Widest OpenAI-compatible effort vocabulary."""
        return OPENAI_COMPAT_WIRE_EFFORTS

    def default_reasoning_config(self, model: str | None = None) -> dict[str, Any] | None:
        """Default to medium reasoning when caller enables reasoning without specifying effort."""
        return {"enabled": True, "effort": "medium"}

    def build_api_kwargs_extras(
        self,
        *,
        reasoning_config: dict[str, Any] | None = None,
        ollama_num_ctx: int | None = None,
        **ctx: Any,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        extra_body: dict[str, Any] = {}
        top_level: dict[str, Any] = {}

        if ollama_num_ctx:
            extra_body["options"] = {"num_ctx": int(ollama_num_ctx)}

        if reasoning_config and isinstance(reasoning_config, dict):
            effort = str(reasoning_config.get("effort") or "").strip().lower()
            base_url = str(ctx.get("base_url") or "")
            if effort == "none" or reasoning_config.get("enabled", True) is False:
                top_level["reasoning_effort"] = (
                    "low" if _always_thinks(ctx.get("model")) else "none"
                )
                if _looks_like_ollama_endpoint(base_url):
                    extra_body["think"] = False
            elif effort and base_url_host_matches(base_url, "api.groq.com"):
                # Groq accepts top-level reasoning_effort only as "none" / "default".
                top_level["reasoning_effort"] = "default"
            elif effort:
                top_level["reasoning_effort"] = clamp_effort(
                    effort, OPENAI_COMPAT_WIRE_EFFORTS
                )

        return extra_body, top_level

    def fetch_models(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 8.0,
    ) -> list[str] | None:
        """Fetch live models only when an endpoint base URL is configured."""
        effective_base = (base_url if base_url is not None else self.base_url) or ""
        if not effective_base.strip():
            return None
        return super().fetch_models(
            api_key=api_key,
            base_url=effective_base,
            timeout=timeout,
        )


openai_compatible = OpenAICompatibleProfile(
    name="openai-compatible",
    aliases=(
        "openai-compat",
        "openai",
        "custom",
        "ollama",
        "local",
        "vllm",
        "llamacpp",
        "llama.cpp",
        "llama-cpp",
        "groq",
        "together",
    ),
    display_name="OpenAI-Compatible",
    description="Any OpenAI-compatible /chat/completions endpoint (Groq, Together, Ollama, vLLM, llama.cpp)",
    signup_url="https://console.groq.com/keys",
    env_vars=("LLM_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY", "TOGETHER_API_KEY"),
    base_url_env_var="LLM_BASE_URL",
    base_url="https://api.groq.com/openai/v1",
    default_model="llama-3.1-8b-instant",
    default_aux_model="llama-3.1-8b-instant",
    hostnames=("api.groq.com", "api.together.xyz", "api.openai.com"),
    fallback_models=(
        "llama-3.1-8b-instant",
        "llama-3.3-70b-versatile",
        "meta-llama/Llama-3.3-8B-Instruct",
    ),
)

register_provider(openai_compatible)
