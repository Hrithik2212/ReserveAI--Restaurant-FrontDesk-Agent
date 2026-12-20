"""Pure-stdlib translator and HTTP client for Gemini's native ``:generateContent`` API.

Converts OpenAI-style chat messages, tool schemas, and tool results into
Gemini's native schema (``systemInstruction``, ``contents``,
``functionDeclarations``, ``functionResponse``, ``thinkingConfig``) and
translates responses back into OpenAI-shape assistant message dicts.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from providers.base import normalize_finish_reason
from providers.reasoning import bare_gemini_model_id

from .family import (
    build_gemini_thinking_config,
    effective_gemini_max_output_tokens,
    gemini_requires_tool_call_ids,
    gemini_sampling_deprecated,
)
from .urls import (
    gemini_accepts_parameters_json_schema,
    normalize_gemini_base_url,
)


def _extract_thought_signature(tool_call: dict[str, Any]) -> str | None:
    """Read a Gemini thought signature from an OpenAI-shape tool call dict."""
    extra = tool_call.get("extra_content")
    if isinstance(extra, dict):
        google = extra.get("google")
        if isinstance(google, dict):
            sig = google.get("thought_signature") or google.get("thoughtSignature")
            if isinstance(sig, str) and sig:
                return sig
        sig = extra.get("thought_signature") or extra.get("thoughtSignature")
        if isinstance(sig, str) and sig:
            return sig
    fn = tool_call.get("function")
    if isinstance(fn, dict):
        sig = fn.get("thought_signature") or fn.get("thoughtSignature")
        if isinstance(sig, str) and sig:
            return sig
    return None


def _convert_schema_for_legacy_gemini(schema: Any) -> Any:
    """Recursively convert JSON Schema ``type: [T, "null"]`` arrays for non-v1beta endpoints."""
    if not isinstance(schema, dict):
        return schema
    out = {k: v for k, v in schema.items() if k not in ("properties", "items", "anyOf", "oneOf", "type")}

    raw_type = schema.get("type")
    if isinstance(raw_type, list):
        non_null = [t for t in raw_type if t != "null"]
        has_null = "null" in raw_type
        if len(non_null) == 1:
            out["type"] = str(non_null[0]).upper()
            if has_null:
                out["nullable"] = True
        elif len(non_null) > 1:
            variants: list[dict[str, Any]] = [{"type": str(t).upper()} for t in non_null]
            if has_null:
                out["nullable"] = True
            out["anyOf"] = variants
    elif isinstance(raw_type, str):
        out["type"] = raw_type.upper()

    if isinstance(schema.get("properties"), dict):
        out["properties"] = {
            k: _convert_schema_for_legacy_gemini(v)
            for k, v in schema["properties"].items()
        }
    if isinstance(schema.get("items"), dict):
        out["items"] = _convert_schema_for_legacy_gemini(schema["items"])
    for key in ("anyOf", "oneOf"):
        if isinstance(schema.get(key), list):
            out[key] = [_convert_schema_for_legacy_gemini(v) for v in schema[key]]
    return out


def _convert_tools(tools: list[dict[str, Any]] | None, *, base_url: str) -> list[dict[str, Any]]:
    """Convert OpenAI function tool definitions to Gemini ``functionDeclarations``."""
    if not tools:
        return []
    use_json_schema = gemini_accepts_parameters_json_schema(base_url)
    declarations: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        fn = tool.get("function") if tool.get("type") == "function" else tool
        if not isinstance(fn, dict) or not fn.get("name"):
            continue
        decl: dict[str, Any] = {"name": fn["name"]}
        if fn.get("description"):
            decl["description"] = fn["description"]
        params = fn.get("parameters")
        if isinstance(params, dict):
            if use_json_schema:
                decl["parametersJsonSchema"] = params
            else:
                decl["parameters"] = _convert_schema_for_legacy_gemini(params)
        declarations.append(decl)
    return [{"functionDeclarations": declarations}] if declarations else []


def _parse_tool_args(raw: Any) -> dict[str, Any]:
    """Decode JSON string tool arguments safely into a dict."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except json.JSONDecodeError:
            return {}
    return {}


def _parse_tool_result(raw: Any) -> dict[str, Any]:
    """Gemini requires ``functionResponse.response`` to be a JSON object."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"result": parsed}
        except json.JSONDecodeError:
            return {"result": raw}
    return {"result": raw}


def to_gemini_payload(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    *,
    model: str,
    temperature: float | None = 0.2,
    max_tokens: int | None = None,
    reasoning_config: dict[str, Any] | None = None,
    base_url: str = "",
) -> dict[str, Any]:
    """Build a native Gemini ``:generateContent`` request body."""
    system_parts: list[dict[str, Any]] = []
    contents: list[dict[str, Any]] = []
    include_ids = gemini_requires_tool_call_ids(model)

    i = 0
    while i < len(messages):
        msg = messages[i]
        role = msg.get("role", "user")

        if role == "system":
            text = msg.get("content")
            if isinstance(text, str) and text:
                system_parts.append({"text": text})
            i += 1
            continue

        if role == "user":
            content = msg.get("content")
            parts: list[dict[str, Any]] = []
            if isinstance(content, str):
                parts.append({"text": content})
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        parts.append({"text": str(block.get("text", ""))})
            if parts:
                contents.append({"role": "user", "parts": parts})
            i += 1
            continue

        if role == "assistant":
            parts = []
            content = msg.get("content")
            if isinstance(content, str) and content:
                parts.append({"text": content})
            for tc in msg.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") or {}
                fc: dict[str, Any] = {
                    "name": fn.get("name", ""),
                    "args": _parse_tool_args(fn.get("arguments")),
                }
                if include_ids and tc.get("id"):
                    fc["id"] = tc["id"]
                part: dict[str, Any] = {"functionCall": fc}
                sig = _extract_thought_signature(tc)
                if sig:
                    part["thoughtSignature"] = sig
                parts.append(part)
            if parts:
                contents.append({"role": "model", "parts": parts})
            i += 1
            continue

        if role == "tool":
            # Group consecutive tool results into a single user turn (parallel tool calls).
            resp_parts: list[dict[str, Any]] = []
            while i < len(messages) and messages[i].get("role") == "tool":
                tmsg = messages[i]
                fr: dict[str, Any] = {
                    "name": tmsg.get("name") or "",
                    "response": _parse_tool_result(tmsg.get("content")),
                }
                if include_ids and tmsg.get("tool_call_id"):
                    fr["id"] = tmsg["tool_call_id"]
                resp_parts.append({"functionResponse": fr})
                i += 1
            if resp_parts:
                contents.append({"role": "user", "parts": resp_parts})
            continue

        i += 1

    payload: dict[str, Any] = {"contents": contents}
    if system_parts:
        payload["systemInstruction"] = {"parts": system_parts}

    gemini_tools = _convert_tools(tools, base_url=base_url)
    if gemini_tools:
        payload["tools"] = gemini_tools

    thinking_config = build_gemini_thinking_config(model, reasoning_config)
    gen_config: dict[str, Any] = {}
    if temperature is not None and not gemini_sampling_deprecated(model):
        gen_config["temperature"] = temperature
    if thinking_config:
        gen_config["thinkingConfig"] = thinking_config
    if max_tokens is not None or thinking_config:
        gen_config["maxOutputTokens"] = effective_gemini_max_output_tokens(
            max_tokens, thinking_config
        )
    if gen_config:
        payload["generationConfig"] = gen_config

    return payload


def from_gemini_response(data: dict[str, Any], *, model: str = "") -> dict[str, Any]:
    """Translate a native Gemini ``generateContent`` response to an OpenAI message dict."""
    candidates = data.get("candidates") or []
    if not candidates:
        return {"role": "assistant", "content": None, "finish_reason": "stop"}

    candidate = candidates[0]
    parts = (candidate.get("content") or {}).get("parts") or []
    text_chunks: list[str] = []
    tool_calls: list[dict[str, Any]] = []

    for idx, part in enumerate(parts):
        if not isinstance(part, dict):
            continue
        if part.get("thought") is True:
            # Do not leak internal reasoning text into the assistant's reply.
            continue
        if "text" in part and isinstance(part["text"], str):
            text_chunks.append(part["text"])
        if "functionCall" in part and isinstance(part["functionCall"], dict):
            fc = part["functionCall"]
            tc: dict[str, Any] = {
                "id": str(fc.get("id") or f"call_{idx + 1}"),
                "type": "function",
                "function": {
                    "name": fc.get("name", ""),
                    "arguments": json.dumps(fc.get("args") or {}),
                },
            }
            sig = part.get("thoughtSignature") or part.get("thought_signature")
            if isinstance(sig, str) and sig:
                tc["extra_content"] = {"google": {"thought_signature": sig}}
            tool_calls.append(tc)

    content = "".join(text_chunks) if text_chunks else None
    finish_reason = normalize_finish_reason(candidate.get("finishReason"))
    message: dict[str, Any] = {
        "role": "assistant",
        "content": content,
        "finish_reason": finish_reason,
    }
    if tool_calls:
        message["tool_calls"] = tool_calls
    return message


def call_gemini_native(
    *,
    api_key: str,
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float | None = 0.2,
    max_tokens: int | None = None,
    reasoning_config: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Send a native Gemini REST ``:generateContent`` request using ``x-goog-api-key``."""
    normalized_base = normalize_gemini_base_url(base_url)
    bare_model = bare_gemini_model_id(model)
    url = f"{normalized_base}/models/{bare_model}:generateContent"
    payload = to_gemini_payload(
        messages,
        tools,
        model=bare_model,
        temperature=temperature,
        max_tokens=max_tokens,
        reasoning_config=reasoning_config,
        base_url=normalized_base,
    )
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return from_gemini_response(data, model=bare_model)
