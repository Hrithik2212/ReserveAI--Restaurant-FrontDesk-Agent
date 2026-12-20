"""Multi-provider LLM client backed by the standalone ``providers/`` registry.

Supports:
- ``openai-compatible`` (Groq, Together, OpenAI, Ollama, vLLM, llama.cpp, LM Studio)
- ``openrouter`` (unified aggregator with routing prefs, sticky sessions, reasoning passthrough)
- ``gemini`` (Google AI Studio OpenAI-compat ``/v1beta/openai`` and native ``/v1beta`` REST)

When no API key is configured, ``get_client()`` returns ``MockLLM`` so the demo
and offline tests run without network access.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import urllib.error
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)

from agent.compat import (
    normalize_tool_schemas,
    project_messages_for_route,
)
from providers import (
    OMIT_TEMPERATURE,
    ProviderProfile,
    detect_provider,
    get_provider_profile,
    profile_for_host,
)
from providers.base import normalize_finish_reason


def _sanitize_messages_for_profile(
    messages: list[dict[str, Any]],
    profile: ProviderProfile,
    *,
    model: str,
    base_url: str,
) -> list[dict[str, Any]]:
    """Strip Gemini thought signatures / ``extra_content`` on non-Gemini routes.

    Returns shallow copies only when stripping occurs so caller history stays intact.
    """
    keep_sigs = bool(
        profile.replays_tool_call_signatures
        and profile.replays_function_thought_signature(model=model, base_url=base_url)
    )
    if keep_sigs:
        return messages

    sanitized: list[dict[str, Any]] = []
    for msg in messages:
        calls = msg.get("tool_calls")
        if msg.get("role") != "assistant" or not isinstance(calls, list):
            sanitized.append(msg)
            continue
        changed = False
        new_calls: list[dict[str, Any]] = []
        for tc in calls:
            if not isinstance(tc, dict):
                new_calls.append(tc)
                continue
            tc_copy = tc
            if "extra_content" in tc_copy:
                tc_copy = {k: v for k, v in tc_copy.items() if k != "extra_content"}
                changed = True
            fn = tc_copy.get("function")
            if isinstance(fn, dict) and ("thought_signature" in fn or "thoughtSignature" in fn):
                tc_copy = {
                    **tc_copy,
                    "function": {
                        k: v
                        for k, v in fn.items()
                        if k not in ("thought_signature", "thoughtSignature")
                    },
                }
                changed = True
            new_calls.append(tc_copy)
        if changed:
            sanitized.append({**msg, "tool_calls": new_calls})
        else:
            sanitized.append(msg)
    return sanitized


def _resolve_base_url(
    profile: ProviderProfile,
    explicit_base_url: str | None,
) -> str:
    """Resolve effective base URL without letting unrelated ``LLM_BASE_URL`` hijack other providers."""
    if explicit_base_url and explicit_base_url.strip():
        return explicit_base_url.strip().rstrip("/")
    if profile.base_url_env_var:
        specific = (os.environ.get(profile.base_url_env_var) or "").strip()
        if specific:
            return specific.rstrip("/")
    generic = (os.environ.get("LLM_BASE_URL") or "").strip()
    if generic:
        if profile.name == "openai-compatible":
            return generic.rstrip("/")
        matched = profile_for_host(generic)
        if matched is not None and matched.name == profile.name:
            return generic.rstrip("/")
    return (profile.base_url or "").strip().rstrip("/")


class APIClient:
    """Provider-profile-driven LLM client (stdlib HTTP only)."""

    def __init__(
        self,
        *,
        provider: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        temperature: float | None = 0.2,
        max_tokens: int | None = None,
        reasoning_config: dict[str, Any] | None = None,
        supports_reasoning: bool = False,
        provider_preferences: dict[str, Any] | None = None,
        ollama_num_ctx: int | None = None,
        session_id: str | None = None,
        timeout: float = 30.0,
    ):
        if provider:
            resolved = get_provider_profile(provider)
            if resolved is None:
                raise ValueError(f"Unknown LLM provider: {provider!r}")
            self.profile: ProviderProfile = resolved
        else:
            detected = detect_provider()
            if detected is None:
                raise RuntimeError("No model provider plugins could be loaded")
            self.profile = detected

        self.provider_name = self.profile.name
        self.key = (
            api_key
            or (os.environ.get("LLM_API_KEY") or "").strip()
            or self.profile.resolve_api_key()
        )
        self.base = _resolve_base_url(self.profile, base_url)
        self.model = (
            model
            or (os.environ.get("LLM_MODEL") or "").strip()
            or self.profile.default_model
        )
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_config = reasoning_config
        self.supports_reasoning = supports_reasoning
        self.provider_preferences = provider_preferences
        self.ollama_num_ctx = ollama_num_ctx
        self.session_id = session_id
        self.timeout = timeout
        self.api_mode = self.profile.api_mode_for_base_url(self.base)

    @property
    def available(self) -> bool:
        return bool(self.key)

    def list_models(self, *, timeout: float = 8.0) -> list[str] | None:
        """Fetch live model IDs via the active provider profile."""
        return self.profile.fetch_models(
            api_key=self.key,
            base_url=self.base,
            timeout=timeout,
        )

    def _build_chat_request(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> tuple[str, dict[str, Any], dict[str, str]]:
        """Build ``(url, json_payload, headers)`` for OpenAI-compatible ``/chat/completions``."""
        norm_tools = normalize_tool_schemas(tools) if tools else None
        projected = project_messages_for_route(
            messages,
            profile=self.profile,
            model=self.model,
            base_url=self.base,
            tools=norm_tools,
            annotate_timestamps=True,
        )
        prepared = self.profile.prepare_messages(projected)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": prepared,
        }
        if norm_tools:
            payload["tools"] = norm_tools
            payload["tool_choice"] = "auto"

        if self.profile.fixed_temperature is OMIT_TEMPERATURE:
            pass
        elif self.profile.fixed_temperature is not None:
            payload["temperature"] = self.profile.fixed_temperature
        elif self.temperature is not None:
            payload["temperature"] = self.temperature

        effective_max_tokens = (
            self.max_tokens
            if self.max_tokens is not None
            else self.profile.get_max_tokens(self.model)
        )
        if effective_max_tokens is not None:
            payload["max_tokens"] = effective_max_tokens

        extra_body_extras, top_level_extras = self.profile.build_api_kwargs_extras(
            reasoning_config=self.reasoning_config,
            supports_reasoning=self.supports_reasoning,
            model=self.model,
            base_url=self.base,
            ollama_num_ctx=self.ollama_num_ctx,
            session_id=self.session_id,
        )
        profile_body = self.profile.build_extra_body(
            session_id=self.session_id,
            provider_preferences=self.provider_preferences,
            model=self.model,
            base_url=self.base,
            reasoning_config=self.reasoning_config,
        )

        extra_headers: dict[str, str] = {}
        for k, v in top_level_extras.items():
            if k == "extra_headers" and isinstance(v, dict):
                extra_headers.update(v)
            elif v is OMIT_TEMPERATURE:
                payload.pop(k, None)
            else:
                payload[k] = v

        # OpenAI-compatible HTTP endpoints accept extra_body keys directly in the JSON body.
        for part in (profile_body, extra_body_extras):
            if not isinstance(part, dict):
                continue
            for k, v in part.items():
                if isinstance(v, dict) and isinstance(payload.get(k), dict):
                    merged = copy.deepcopy(payload[k])
                    merged.update(v)
                    payload[k] = merged
                else:
                    payload[k] = v

        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        headers.update(self.profile.default_headers)
        profile_headers = self.profile.request_headers(
            base_url=self.base,
            model=self.model,
            api_key=self.key or "",
        )
        headers.update(profile_headers)
        if (
            self.key
            and "Authorization" not in headers
            and "x-goog-api-key" not in headers
        ):
            headers["Authorization"] = f"Bearer {self.key}"
        headers.update(extra_headers)

        url = self.base.rstrip("/") + "/chat/completions"
        return url, payload, headers

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if self.api_mode == "gemini_native":
            from plugins.model_providers.gemini.native import call_gemini_native

            norm_tools = normalize_tool_schemas(tools) if tools else None
            projected = project_messages_for_route(
                messages,
                profile=self.profile,
                model=self.model,
                base_url=self.base,
                tools=norm_tools,
                annotate_timestamps=True,
                merge_system=False,
            )
            try:
                return call_gemini_native(
                    api_key=self.key or "",
                    base_url=self.base,
                    model=self.model,
                    messages=projected,
                    tools=norm_tools,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    reasoning_config=self.reasoning_config,
                    timeout=self.timeout,
                )
            except urllib.error.HTTPError as exc:
                body_text = ""
                try:
                    body_text = exc.read().decode("utf-8", errors="replace")[:600]
                except Exception:
                    pass
                raise RuntimeError(
                    f"LLM HTTP {exc.code} ({self.provider_name}/{self.model}): {body_text or exc.reason}"
                ) from exc

        url, payload, headers = self._build_chat_request(messages, tools)
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body_text = ""
            try:
                body_text = exc.read().decode("utf-8", errors="replace")[:600]
            except Exception:
                pass
            raise RuntimeError(
                f"LLM HTTP {exc.code} ({self.provider_name}/{self.model}): {body_text or exc.reason}"
            ) from exc

        choice = data["choices"][0]
        msg = dict(choice["message"])
        # Strip inline <thought>...</thought> or <think>...</think> blocks emitted by
        # models like Gemma 4 over OpenAI-compat endpoints so reasoning never leaks to users.
        if isinstance(msg.get("content"), str) and ("<thought>" in msg["content"] or "<think>" in msg["content"]):
            cleaned_content = re.sub(
                r"<(?:thought|think)>[\s\S]*?</(?:thought|think)>\s*",
                "",
                msg["content"],
                flags=re.IGNORECASE,
            ).strip()
            msg["content"] = cleaned_content or None
        if "finish_reason" in choice:
            msg["finish_reason"] = normalize_finish_reason(choice.get("finish_reason"))
        return msg


class MockLLM:
    """Offline fallback: regex intent -> same tool-call shape as the API."""

    available = False
    provider_name = "mock"
    model = "offline-mock"

    def chat(self, messages, tools):
        if messages and messages[-1]["role"] == "tool":
            r = json.loads(messages[-1]["content"])
            if "venues" in r and r["venues"]:
                lines = [
                    f"{v['name']} ({v['id']}) - {', '.join(v['cuisines'])}, rated {v['rating']}, Rs {v['avg_cost_for_two']} for two"
                    for v in r["venues"][:3]
                ]
                return {
                    "role": "assistant",
                    "content": "Here are good options:\n"
                    + "\n".join(lines)
                    + "\nTell me the venue id, date, time and your name and I will hold a table. (Offline mock mode - set LLM_API_KEY for the live model.)",
                }
            return {"role": "assistant", "content": f"Done: {r}"}
        last = [m for m in messages if m["role"] == "user"][-1]["content"].lower()

        def call(name, args):
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "mock1",
                        "type": "function",
                        "function": {"name": name, "arguments": json.dumps(args)},
                    }
                ],
            }

        m = re.search(r"cancel\s+(bk-[a-z0-9]+)", last)
        if m:
            return call("cancel_booking", {"booking_id": m.group(1).upper()})
        m = re.search(r"confirm\s+(bk-[a-z0-9]+)", last)
        if m:
            return call("confirm_booking", {"booking_id": m.group(1).upper()})
        if any(w in last for w in ["book", "reserve", "table for"]):
            size = re.search(r"(\d+)\s*(people|guests|persons)?", last)
            return call(
                "search_venues",
                {"party_size": int(size.group(1)) if size else 2, "limit": 5},
            )
        return call("search_venues", {"limit": 5})


class FallbackLLMClient:
    """Tries an ordered list of LLM clients, falling back transparently on failure."""

    def __init__(self, clients: list[Any]):
        if not clients:
            raise ValueError("FallbackLLMClient requires at least one client")
        self.clients = list(clients)
        self.provider_name = str(getattr(self.clients[0], "provider_name", "unknown"))
        self.model = str(getattr(self.clients[0], "model", "unknown"))
        self.available = any(getattr(c, "available", False) for c in self.clients)
        self.attempts: list[dict[str, Any]] = []

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        errors: list[str] = []
        for idx, client in enumerate(self.clients):
            pname = str(getattr(client, "provider_name", "unknown"))
            mname = str(getattr(client, "model", "unknown"))
            try:
                resp = client.chat(messages, tools)
                self.provider_name = pname
                self.model = mname
                self.attempts.append({"provider": pname, "model": mname, "ok": True})
                if idx > 0:
                    logger.warning(
                        "LLM fallback succeeded on %s/%s after %d failed attempt(s)",
                        pname,
                        mname,
                        idx,
                    )
                return resp
            except Exception as exc:
                err_msg = f"{pname}/{mname}: {type(exc).__name__}: {exc}"
                errors.append(err_msg)
                self.attempts.append({"provider": pname, "model": mname, "ok": False, "error": str(exc)[:300]})
                logger.warning("LLM attempt failed (%s); trying next fallback if available", err_msg)
        raise RuntimeError("All LLM providers failed — " + " | ".join(errors))


def get_client(**kwargs: Any):
    """Return an active ``APIClient`` when credentials exist, otherwise ``MockLLM``."""
    client = APIClient(**kwargs)
    return client if client.available else MockLLM()
