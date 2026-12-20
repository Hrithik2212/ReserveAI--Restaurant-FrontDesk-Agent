"""Vaaya AI OpenAI-compatible provider profile.

Serves ``https://vaaya.ai/api/llm/v1`` using ``VAAYA_API_KEY`` with
``google/gemma-4-26b-a4b-it:free`` as the default model.
"""

from __future__ import annotations

from providers import register_provider
from providers.base import ProviderProfile


vaaya = ProviderProfile(
    name="vaaya",
    aliases=("vaaya-ai", "vayaa"),
    display_name="Vaaya",
    description="Vaaya OpenAI-compatible API (Gemma 4 26B A4B free + multi-model router)",
    signup_url="https://vaaya.ai",
    env_vars=("VAAYA_API_KEY",),
    base_url_env_var="VAAYA_BASE_URL",
    base_url="https://vaaya.ai/api/llm/v1",
    models_url="https://vaaya.ai/api/llm/v1/models",
    hostnames=("vaaya.ai",),
    default_model="google/gemma-4-26b-a4b-it:free",
    default_aux_model="google/gemma-4-26b-a4b-it:free",
    aggregator=True,
    fallback_models=(
        "google/gemma-4-26b-a4b-it:free",
        "vaaya/free",
        "deepseek/deepseek-v4-flash:free",
        "openai/gpt-oss-120b:free",
    ),
)

register_provider(vaaya)
