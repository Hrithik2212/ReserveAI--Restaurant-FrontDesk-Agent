"""Offline unit tests for the ported provider registry, plugins, and APIClient."""

from __future__ import annotations

import json
import os
import pathlib
import sys
import urllib.request
from contextlib import contextmanager
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from agent.agent import ReservationAgent
from agent.llm import APIClient, MockLLM, get_client
from agent.tools import TOOL_SCHEMAS
from providers import (
    OMIT_TEMPERATURE,
    detect_provider,
    get_plugin_manifest,
    get_provider_profile,
    list_providers,
    profile_for_host,
    reset_registry,
)
from providers.base import base_url_host_matches, normalize_finish_reason
from providers.reasoning import OPENAI_COMPAT_WIRE_EFFORTS, clamp_effort


class _FakeHTTPResponse:
    def __init__(self, payload: dict | list):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@contextmanager
def _capture_urlopen(response_payload):
    captured: list[urllib.request.Request] = []

    def fake_urlopen(req, timeout=30):
        captured.append(req)
        return _FakeHTTPResponse(response_payload)

    with patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
        yield captured


@contextmanager
def _clean_env(overrides: dict[str, str] | None = None):
    keys = (
        "LLM_PROVIDER",
        "LLM_API_KEY",
        "LLM_BASE_URL",
        "LLM_MODEL",
        "VAAYA_API_KEY",
        "VAAYA_BASE_URL",
        "OPENAI_API_KEY",
        "GROQ_API_KEY",
        "TOGETHER_API_KEY",
        "OPENROUTER_API_KEY",
        "OPENROUTER_BASE_URL",
        "OPENROUTER_HTTP_REFERER",
        "OPENROUTER_X_TITLE",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_BASE_URL",
    )
    saved = {k: os.environ.get(k) for k in keys}
    try:
        for k in keys:
            os.environ.pop(k, None)
        if overrides:
            os.environ.update(overrides)
        yield
    finally:
        for k in keys:
            if saved[k] is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = saved[k]


def test_registry_discovery_and_aliases():
    reset_registry()
    providers = list_providers()
    names = {p.name for p in providers}
    assert names == {"vaaya", "openai-compatible", "openrouter", "gemini"}, names
    assert len(providers) == 4

    # Manifests loaded
    for dir_name in ("vaaya", "openai-compatible", "openrouter", "gemini"):
        m = get_plugin_manifest(dir_name)
        assert m.get("kind") == "model-provider", m

    # Aliases resolve to canonical profiles
    for alias in ("vaaya-ai", "vayaa"):
        assert get_provider_profile(alias).name == "vaaya"
    for alias in ("custom", "ollama", "vllm", "llamacpp", "llama.cpp", "groq", "together", "openai"):
        assert get_provider_profile(alias).name == "openai-compatible"
    assert get_provider_profile("or").name == "openrouter"
    for alias in ("google", "google-gemini", "google-ai-studio", "gemini-ai"):
        assert get_provider_profile(alias).name == "gemini"

    # Host lookup & lookalike protection
    assert profile_for_host("https://vaaya.ai/api/llm/v1").name == "vaaya"
    assert profile_for_host("https://openrouter.ai/api/v1").name == "openrouter"
    assert profile_for_host("https://generativelanguage.googleapis.com/v1beta/openai").name == "gemini"
    assert profile_for_host("https://api.groq.com/openai/v1").name == "openai-compatible"
    assert profile_for_host("https://api.groq.com.evil.example/v1") is None
    assert not base_url_host_matches("https://api.groq.com.evil.example/v1", "api.groq.com")


def test_no_hermes_agent_imports():
    get_provider_profile("gemini")
    bad = [m for m in sys.modules if "hermes" in m.lower()]
    assert not bad, f"Unexpected hermes imports: {bad}"


def test_detect_provider_precedence():
    assert detect_provider({"VAAYA_API_KEY": "vaaya-test", "GEMINI_API_KEY": "gm-test", "OPENROUTER_API_KEY": "or-test"}).name == "vaaya"
    assert detect_provider({"LLM_PROVIDER": "gemini"}).name == "gemini"
    assert detect_provider({"LLM_BASE_URL": "https://openrouter.ai/api/v1"}).name == "openrouter"
    assert detect_provider({"OPENROUTER_API_KEY": "sk-or-test"}).name == "openrouter"
    assert detect_provider({"GEMINI_API_KEY": "gm-test"}).name == "gemini"
    assert detect_provider({"GOOGLE_API_KEY": "gg-test"}).name == "gemini"
    assert detect_provider({"LLM_API_KEY": "sk-test"}).name == "openai-compatible"
    assert detect_provider({}).name == "openai-compatible"


def test_reasoning_clamp_effort():
    assert clamp_effort("medium", OPENAI_COMPAT_WIRE_EFFORTS) == "medium"
    assert clamp_effort("ultra", OPENAI_COMPAT_WIRE_EFFORTS) == "max"
    assert clamp_effort("xhigh", ("low", "medium", "high")) == "high"
    # Never degrades enabled request to "none"
    assert clamp_effort("minimal", ("none", "low", "high")) == "low"
    # Unknown custom effort passes through
    assert clamp_effort("turbo", ("low", "high")) == "turbo"
    # Declared override wins
    assert clamp_effort("medium", ("low", "high"), overrides={"medium": "high"}) == "high"


def test_openai_compatible_quirks():
    p = get_provider_profile("openai-compatible")

    # Ollama detection: port 11434 or ollama host label only
    extra, top = p.build_api_kwargs_extras(
        reasoning_config={"enabled": False},
        ollama_num_ctx=8192,
        base_url="http://localhost:11434/v1",
        model="qwen3:8b",
    )
    assert extra == {"options": {"num_ctx": 8192}, "think": False}
    assert top == {"reasoning_effort": "none"}

    # Non-Ollama localhost must not receive think=False
    extra, top = p.build_api_kwargs_extras(
        reasoning_config={"enabled": False},
        base_url="http://localhost:8000/v1",
        model="local-model",
    )
    assert "think" not in extra
    assert top == {"reasoning_effort": "none"}

    # Self-hosted Ollama subdomain label matches; substring lookalikes do not
    extra, _ = p.build_api_kwargs_extras(
        reasoning_config={"enabled": False},
        base_url="https://ollama.internal/v1",
        model="local-model",
    )
    assert extra.get("think") is False

    extra, _ = p.build_api_kwargs_extras(
        reasoning_config={"enabled": False},
        base_url="https://myollama.evil.example/v1",
        model="local-model",
    )
    assert "think" not in extra

    # Groq maps graded effort to "default"
    _, top = p.build_api_kwargs_extras(
        reasoning_config={"enabled": True, "effort": "high"},
        base_url="https://api.groq.com/openai/v1",
        model="llama-3.1-8b-instant",
    )
    assert top == {"reasoning_effort": "default"}

    # Always-thinks model gets "low" instead of "none"
    _, top = p.build_api_kwargs_extras(
        reasoning_config={"enabled": False},
        base_url="https://api.example.com/v1",
        model="org/MiniMax-M4",
    )
    assert top == {"reasoning_effort": "low"}

    # fetch_models returns None when base_url is empty
    assert p.fetch_models(base_url="") is None


def test_openrouter_quirks_and_cache():
    p = get_provider_profile("openrouter")
    p.invalidate_catalog_cache()

    # Sticky session + provider prefs + speed-tier pin
    body = p.build_extra_body(
        session_id="sess-123",
        provider_preferences={"sort": "price"},
        model="openai/gpt-6-astra-fast",
    )
    assert body["session_id"] == "sess-123"
    assert body["provider"] == {"sort": "price", "only": ["openai/fast"]}

    # Base slug keeps explicit user "only"
    body = p.build_extra_body(
        provider_preferences={"only": ["azure"]},
        model="openai/gpt-6-astra",
    )
    assert body["provider"] == {"only": ["azure"]}

    # Pareto router plugin validation
    assert p.build_extra_body(model="openrouter/pareto-code", openrouter_min_coding_score=0.75)["plugins"] == [
        {"id": "pareto-router", "min_coding_score": 0.75}
    ]
    assert "plugins" not in p.build_extra_body(model="openrouter/pareto-code", openrouter_min_coding_score=1.5)

    # Speed-tier slug rewrite + reasoning + Grok header
    extra, top = p.build_api_kwargs_extras(
        reasoning_config={"enabled": True, "effort": "xhigh"},
        supports_reasoning=True,
        model="openai/gpt-6-astra-fast",
    )
    assert top["model"] == "openai/gpt-6-astra"
    assert extra["reasoning"] == {"enabled": True, "effort": "xhigh"}

    # Mandatory Anthropic model uses verbosity instead of reasoning
    extra, top = p.build_api_kwargs_extras(
        reasoning_config={"enabled": True, "effort": "high"},
        supports_reasoning=True,
        model="anthropic/claude-sonnet-4.6",
    )
    assert "reasoning" not in extra
    assert top["verbosity"] == "high"

    # Grok sticky header
    _, top = p.build_api_kwargs_extras(
        model="x-ai/grok-4",
        session_id="conv-abc",
    )
    assert top["extra_headers"] == {"x-grok-conv-id": "conv-abc"}

    # Attribution headers from env
    with _clean_env({"OPENROUTER_HTTP_REFERER": "https://example.com", "OPENROUTER_X_TITLE": "GoodFoods"}):
        hdrs = p.request_headers(base_url="https://openrouter.ai/api/v1")
        assert hdrs == {"HTTP-Referer": "https://example.com", "X-Title": "GoodFoods"}

    # Public unauthenticated fetch_models + caching
    with _capture_urlopen({"data": [{"id": "openai/gpt-5.4"}, {"id": "google/gemini-2.5-flash"}]}) as cap:
        m1 = p.fetch_models(api_key="should-not-be-sent")
        m2 = p.fetch_models()
    assert m1 == ["openai/gpt-5.4", "google/gemini-2.5-flash"]
    assert m2 == m1
    assert len(cap) == 1
    assert cap[0].get_header("Authorization") is None
    p.invalidate_catalog_cache()


def test_gemini_urls_and_family():
    get_provider_profile("gemini")
    from plugins.model_providers.gemini.family import (
        GEMINI_DEFAULT_MAX_OUTPUT_TOKENS,
        build_gemini_thinking_config,
        effective_gemini_max_output_tokens,
        gemini_requires_tool_call_ids,
        gemini_sampling_deprecated,
        gemini_uses_thinking_level,
        gemini_version,
        snake_case_gemini_thinking_config,
    )
    from plugins.model_providers.gemini.urls import (
        VERTEX_EXPRESS_BASE_URL,
        is_gemini_openai_compat_base_url,
        is_native_gemini_base_url,
        normalize_gemini_base_url,
    )

    assert is_native_gemini_base_url("https://generativelanguage.googleapis.com/v1beta")
    assert not is_native_gemini_base_url("https://generativelanguage.googleapis.com/v1beta/openai")
    assert is_gemini_openai_compat_base_url("https://generativelanguage.googleapis.com/v1beta/openai/")
    assert not is_native_gemini_base_url("https://generativelanguage.googleapis.com.evil.example/v1beta")
    assert normalize_gemini_base_url("https://generativelanguage.googleapis.com") == (
        "https://generativelanguage.googleapis.com/v1beta"
    )
    assert normalize_gemini_base_url("https://generativelanguage.googleapis.com/v1beta/openai/") == (
        "https://generativelanguage.googleapis.com/v1beta"
    )
    assert normalize_gemini_base_url("https://aiplatform.googleapis.com") == VERTEX_EXPRESS_BASE_URL
    assert not is_native_gemini_base_url(
        "https://aiplatform.googleapis.com/v1/projects/p/locations/global/endpoints/openapi"
    )

    assert gemini_version("google/gemini-3.8-flash") == (3, 8)
    assert gemini_version("gemini-helium") == (4, 0)
    assert gemini_requires_tool_call_ids("gemini-3.5-flash")
    assert not gemini_requires_tool_call_ids("gemini-2.5-flash")
    assert gemini_uses_thinking_level("gemini-flash-latest")
    assert gemini_sampling_deprecated("gemini-3.6-flash")
    assert not gemini_sampling_deprecated("gemini-2.5-flash")

    assert build_gemini_thinking_config("gemini-2.5-flash", {"enabled": False}) == {
        "includeThoughts": False,
        "thinkingBudget": 0,
    }
    assert build_gemini_thinking_config("gemini-4-argon", {"enabled": False}) == {
        "includeThoughts": False,
        "thinkingLevel": "low",
    }
    assert build_gemini_thinking_config("gemini-helium", {"enabled": False}) == {
        "includeThoughts": False,
        "thinkingLevel": "minimal",
    }
    assert build_gemini_thinking_config("gemini-helium", {"enabled": True, "effort": "xhigh"}) == {
        "includeThoughts": True,
        "thinkingLevel": "xhigh",
    }
    assert build_gemini_thinking_config("gemma-4-26b", {"enabled": True}) is None

    snake = snake_case_gemini_thinking_config({"includeThoughts": True, "thinkingLevel": "HIGH"})
    assert snake == {"include_thoughts": True, "thinking_level": "high"}
    assert effective_gemini_max_output_tokens(256, {"includeThoughts": True, "thinkingLevel": "high"}) == (
        GEMINI_DEFAULT_MAX_OUTPUT_TOKENS
    )
    assert effective_gemini_max_output_tokens(256, {"includeThoughts": False, "thinkingLevel": "low"}) == 256


def test_gemini_native_translation():
    get_provider_profile("gemini")
    from plugins.model_providers.gemini.native import from_gemini_response, to_gemini_payload

    messages = [
        {"role": "system", "content": "Be helpful."},
        {"role": "user", "content": "Find Italian in Indiranagar"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "search_venues", "arguments": '{"area": "Indiranagar"}'},
                    "extra_content": {"google": {"thought_signature": "sig-xyz"}},
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "name": "search_venues",
            "content": '["v1"]',
        },
    ]
    tools = [
        {
            "type": "function",
            "function": {
                "name": "search_venues",
                "description": "Search venues",
                "parameters": {
                    "type": "object",
                    "properties": {"area": {"type": ["string", "null"]}},
                },
            },
        }
    ]
    payload = to_gemini_payload(
        messages,
        tools,
        model="gemini-3.8-flash",
        temperature=0.2,
        reasoning_config={"enabled": True, "effort": "high"},
        base_url="https://generativelanguage.googleapis.com/v1beta",
    )
    assert payload["systemInstruction"] == {"parts": [{"text": "Be helpful."}]}
    assert payload["contents"][1]["role"] == "model"
    fc_part = payload["contents"][1]["parts"][0]
    assert fc_part["functionCall"]["id"] == "call_1"
    assert fc_part["thoughtSignature"] == "sig-xyz"
    assert payload["contents"][2]["parts"][0]["functionResponse"] == {
        "name": "search_venues",
        "response": {"result": ["v1"]},
        "id": "call_1",
    }
    assert "parametersJsonSchema" in payload["tools"][0]["functionDeclarations"][0]
    assert "temperature" not in payload["generationConfig"]  # 3.6+ deprecated

    # Non-v1beta converts type arrays to nullable
    legacy = to_gemini_payload(
        messages[:2],
        tools,
        model="gemini-2.5-flash",
        base_url="https://generativelanguage.googleapis.com/v1",
    )
    area_prop = legacy["tools"][0]["functionDeclarations"][0]["parameters"]["properties"]["area"]
    assert area_prop == {"type": "STRING", "nullable": True}

    # Response parsing skips thought: true and preserves thoughtSignature
    msg = from_gemini_response(
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"text": "internal thought", "thought": True},
                            {"text": "Here you go!"},
                            {
                                "functionCall": {"id": "fc9", "name": "hold_table", "args": {"party_size": 4}},
                                "thoughtSignature": "sig-999",
                            },
                        ]
                    },
                }
            ]
        }
    )
    assert msg["content"] == "Here you go!"
    assert msg["finish_reason"] == "stop"
    assert msg["tool_calls"][0]["id"] == "fc9"
    assert msg["tool_calls"][0]["extra_content"] == {"google": {"thought_signature": "sig-999"}}


def test_gemini_profile_modes_and_models():
    p = get_provider_profile("gemini")
    assert p.api_mode_for_base_url("https://generativelanguage.googleapis.com/v1beta/openai") == "chat_completions"
    assert p.api_mode_for_base_url("https://generativelanguage.googleapis.com/v1beta") == "gemini_native"
    assert p.request_headers(base_url="https://generativelanguage.googleapis.com/v1beta", api_key="k1") == {
        "x-goog-api-key": "k1"
    }
    assert p.request_headers(base_url="https://generativelanguage.googleapis.com/v1beta/openai", api_key="k1") == {
        "Authorization": "Bearer k1"
    }
    assert p.build_extra_body(
        model="gemini-3.8-flash",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        reasoning_config={"enabled": True, "effort": "medium"},
    ) == {"google": {"thinking_config": {"include_thoughts": True, "thinking_level": "medium"}}}
    _, top = p.build_api_kwargs_extras(model="gemini-3.8-flash")
    assert top["temperature"] is OMIT_TEMPERATURE

    with _capture_urlopen(
        {
            "models": [
                {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
            ]
        }
    ) as cap:
        models = p.fetch_models(
            api_key="k1",
            base_url="https://generativelanguage.googleapis.com/v1beta",
        )
    assert models == ["gemini-2.5-flash"]
    assert cap[0].get_header("X-goog-api-key") == "k1"


def test_api_client_all_providers_and_agent_loop():
    with _clean_env():
        # No keys -> MockLLM
        assert isinstance(get_client(), MockLLM)

    # Leftover LLM_BASE_URL must not hijack explicit openrouter/gemini provider
    with _clean_env({"LLM_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "or-k", "LLM_BASE_URL": "https://api.groq.com/openai/v1"}):
        c = APIClient()
        assert c.provider_name == "openrouter"
        assert c.base == "https://openrouter.ai/api/v1"

    # Non-Gemini provider strips Gemini extra_content / thought_signature
    msg_with_sig = [
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "search_venues", "arguments": "{}", "thought_signature": "s"},
                    "extra_content": {"google": {"thought_signature": "s"}},
                }
            ],
        },
    ]
    or_client = APIClient(
        provider="openrouter",
        api_key="or-k",
        model="x-ai/grok-4",
        session_id="s-1",
        provider_preferences={"order": ["xai"]},
    )
    with _capture_urlopen(
        {"choices": [{"finish_reason": "STOP", "message": {"role": "assistant", "content": "Booked!"}}]}
    ) as cap:
        out = or_client.chat(msg_with_sig, TOOL_SCHEMAS)
    assert out["content"] == "Booked!"
    assert out["finish_reason"] == "stop"
    sent = json.loads(cap[0].data.decode("utf-8"))
    assert "extra_content" not in sent["messages"][1]["tool_calls"][0]
    assert "thought_signature" not in sent["messages"][1]["tool_calls"][0]["function"]
    assert sent["session_id"] == "s-1"
    assert sent["provider"] == {"order": ["xai"]}
    assert cap[0].get_header("X-grok-conv-id") == "s-1"
    assert normalize_finish_reason("MAX_TOKENS") == "length"

    # Gemini native end-to-end inside ReservationAgent after cold reset
    reset_registry()
    g_client = APIClient(
        provider="gemini",
        api_key="gm-k",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        model="gemini-3.8-flash",
    )
    assert g_client.api_mode == "gemini_native"
    responses = [
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {
                                "functionCall": {"id": "tc1", "name": "search_venues", "args": {"area": "Indiranagar", "limit": 2}},
                                "thoughtSignature": "sig-live",
                            }
                        ]
                    },
                }
            ]
        },
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": "Found 2 places in Indiranagar."}]},
                }
            ]
        },
    ]
    seen_reqs: list[urllib.request.Request] = []

    def seq_urlopen(req, timeout=30):
        seen_reqs.append(req)
        return _FakeHTTPResponse(responses.pop(0))

    with patch.object(urllib.request, "urlopen", side_effect=seq_urlopen):
        agent = ReservationAgent(client=g_client)
        reply = agent.chat("Italian in Indiranagar")

    assert reply == "Found 2 places in Indiranagar."
    assert len(agent.trace) == 1 and agent.trace[0]["tool"] == "search_venues"
    assert seen_reqs[0].full_url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
    assert seen_reqs[0].get_header("X-goog-api-key") == "gm-k"
    second_body = json.loads(seen_reqs[1].data.decode("utf-8"))
    assert second_body["contents"][1]["parts"][0]["functionCall"]["id"] == "tc1"
    assert second_body["contents"][2]["parts"][0]["functionResponse"]["name"] == "search_venues"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
