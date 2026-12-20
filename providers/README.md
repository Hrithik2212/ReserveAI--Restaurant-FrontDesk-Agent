# providers/

Standalone, stdlib-only provider profile registry and base class for this
repository.

Each inference provider is declared once as a `ProviderProfile` plugin under
`plugins/model-providers/<name>/`. The transport in `agent/llm.py` reads
endpoints, headers, message preprocessing, `extra_body` quirks, reasoning
clamping, and model listing directly from the active profile.

## Layout

```text
providers/
├── base.py         ProviderProfile dataclass, OMIT_TEMPERATURE sentinel, URL helpers
├── reasoning.py    EFFORT_LADDER, clamp_effort(), Gemini 4 effort helpers
├── __init__.py     Lazy plugin discovery registry (register/get/list/detect)
└── README.md       This file

plugins/model-providers/
├── openai-compatible/   Generic OpenAI-compatible endpoints (Groq, Together, Ollama, vLLM, llama.cpp)
├── openrouter/          OpenRouter aggregator (routing prefs, sticky session, reasoning passthrough)
└── gemini/              Google Gemini AI (OpenAI-compat /v1beta/openai + native /v1beta REST)
```

## Usage

```python
from providers import detect_provider, get_provider_profile, list_providers

# Explicit lookup (canonical name or alias)
profile = get_provider_profile("openrouter")   # alias: "or"
profile = get_provider_profile("gemini")       # aliases: "google", "google-ai-studio"
profile = get_provider_profile("ollama")       # alias for "openai-compatible"

# Auto-detect from environment (LLM_PROVIDER -> LLM_BASE_URL -> API key env vars)
active = detect_provider()
```

## Adding a Provider Plugin

1. Create `plugins/model-providers/<your-provider>/plugin.yaml`:

   ```yaml
   name: your-provider-provider
   kind: model-provider
   version: 1.0.0
   description: Short description of the provider
   ```

2. Create `plugins/model-providers/<your-provider>/__init__.py`:

   ```python
   from providers import register_provider
   from providers.base import ProviderProfile

   profile = ProviderProfile(
       name="your-provider",
       aliases=("yp",),
       display_name="Your Provider",
       env_vars=("YOUR_PROVIDER_API_KEY",),
       base_url="https://api.example.com/v1",
       default_model="your-default-model",
   )
   register_provider(profile)
   ```

Discovery runs lazily on the first call to `get_provider_profile()`,
`list_providers()`, `profile_for_host()`, or `detect_provider()`.
