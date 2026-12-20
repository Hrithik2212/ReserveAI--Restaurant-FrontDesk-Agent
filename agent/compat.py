"""Cross-model context, schema, tool-call repair, and IST timestamp helpers.

Ported from ``hermes-agent`` so switching providers/models mid-conversation
(Gemini native/OpenAI-compat <-> OpenRouter <-> Groq/OpenAI-compatible)
never triggers HTTP 400 schema, tool-call pairing, ID collision, or stray
provider-field errors.

Sources adapted from ``hermes-agent/agent/``:
- ``message_sanitization.py``: surrogate scrub, ``coerce_tool_name``,
  string-aware JSON closer rebalancer for malformed ``tool_call.arguments``.
- ``replay_cleanup.py``: strip interrupted/dangling tool-call tails on resume.
- ``agent_runtime_helpers.py``: invalid-role drop, empty ``tool_calls`` drop,
  ID dedupe/normalization, positional pairing, tool-result name realignment.
- ``reasoning_params.py``: strip provider-specific fields per target route.
- ``tool_history_as_text.py``: flatten tool history for tools-free calls.
- ``moonshot_schema.py``: flatten Pydantic v2 ``$defs``/``$ref``/``anyOf``
  nullables, drop invalid enums, guarantee ``required`` arrays on objects.

All functions are pure with respect to caller-owned history and schemas:
canonical history retains timestamps and provider sidecars (e.g., Gemini
``thought_signature``) while outbound wire copies are projected safely.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30), name="IST")

# Lone UTF-16 surrogates crash json.dumps / HTTP encoders on strict providers.
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")

# OpenAI / Gemini / Anthropic / Responses all constrain function.name to this.
_VALID_TOOL_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# Valid chat message roles accepted across providers.
_VALID_ROLES = frozenset({"system", "user", "assistant", "tool"})

# Idempotency regex for IST wire prefix: "[2026-12-19 16:30 IST] ..."
_TIMESTAMP_PREFIX_RE = re.compile(r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2} IST\]\s*")

# Non-wire metadata keys preserved in canonical history but stripped before API calls.
_INTERNAL_MESSAGE_KEYS = frozenset(
    {
        "timestamp",
        "created_at",
        "provider",
        "model_id",
        "display_kind",
        "display_metadata",
        "effect_disposition",
        "tool_name",
        "api_content",
        "_db_persisted",
        "_row_id",
    }
)

# Fields introduced by Codex Responses / vendor extensions that 400 strict Chat Completions.
_FOREIGN_TOOL_CALL_FIELDS = frozenset(
    {
        "call_id",
        "status",
        "phase",
        "namespace",
        "output",
        "summary",
        "reasoning",
        "reasoning_details",
        "signature",
    }
)

# Schema keys mapped to dict[str, schema] vs list[schema] vs single schema node.
_SCHEMA_MAP_KEYS = frozenset({"properties", "patternProperties", "$defs", "definitions"})
_SCHEMA_LIST_KEYS = frozenset({"anyOf", "oneOf", "allOf", "prefixItems"})
_SCHEMA_NODE_KEYS = frozenset(
    {"items", "contains", "not", "additionalProperties", "propertyNames", "if", "then", "else"}
)
_SCALAR_TYPES = frozenset({"string", "integer", "number", "boolean"})
_JSON_CLOSERS = {"{": "}", "[": "]"}


# ---------------------------------------------------------------------------
# 1. IST Timestamp Helpers
# ---------------------------------------------------------------------------

def now_ist_datetime() -> datetime:
    """Return current timezone-aware IST datetime."""
    return datetime.now(IST)


def coerce_ist_iso(ts: datetime | str | None = None) -> str:
    """Normalize a datetime/ISO string/None into canonical IST ISO-8601 (``+05:30``)."""
    if ts is None:
        dt = now_ist_datetime()
    elif isinstance(ts, datetime):
        dt = ts.astimezone(IST) if ts.tzinfo else ts.replace(tzinfo=IST)
    elif isinstance(ts, str) and ts.strip():
        raw = ts.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
            dt = parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)
        except ValueError:
            dt = now_ist_datetime()
    else:
        dt = now_ist_datetime()
    return dt.isoformat()


def format_ist_bracket(ts: datetime | str | None) -> str:
    """Format a timestamp as compact ``[YYYY-MM-DD HH:MM IST]`` label."""
    if ts is None:
        return ""
    if isinstance(ts, datetime):
        dt = ts.astimezone(IST) if ts.tzinfo else ts.replace(tzinfo=IST)
    elif isinstance(ts, str) and ts.strip():
        raw = ts.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
            dt = parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)
        except ValueError:
            return ""
    else:
        return ""
    return f"[{dt.strftime('%Y-%m-%d %H:%M')} IST]"


def annotate_message_timestamps(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefix ``[YYYY-MM-DD HH:MM IST] `` onto ``user`` and ``assistant`` text copies.

    - Idempotent: won't double-prefix if already annotated.
    - Leaves ``system`` and ``tool`` JSON payloads completely untouched.
    - Never mutates caller message dicts.
    """
    out: list[dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        ts = msg.get("timestamp") or msg.get("created_at")
        if role not in ("user", "assistant") or not ts:
            out.append(dict(msg))
            continue

        prefix = format_ist_bracket(ts)
        if not prefix:
            out.append(dict(msg))
            continue

        content = msg.get("content")
        if isinstance(content, str) and content.strip():
            if _TIMESTAMP_PREFIX_RE.match(content):
                out.append(dict(msg))
            else:
                copied = dict(msg)
                copied["content"] = f"{prefix} {content}"
                out.append(copied)
        elif isinstance(content, list):
            # Multimodal text-block list: annotate first text part once.
            new_blocks = []
            annotated = False
            for block in content:
                if (
                    not annotated
                    and isinstance(block, dict)
                    and block.get("type") == "text"
                    and isinstance(block.get("text"), str)
                    and block["text"].strip()
                ):
                    txt = block["text"]
                    if not _TIMESTAMP_PREFIX_RE.match(txt):
                        new_blocks.append({**block, "text": f"{prefix} {txt}"})
                    else:
                        new_blocks.append(dict(block))
                    annotated = True
                else:
                    new_blocks.append(dict(block) if isinstance(block, dict) else block)
            copied = dict(msg)
            copied["content"] = new_blocks
            out.append(copied)
        else:
            # Assistant message with only tool_calls (content is None/"") stays untouched.
            out.append(dict(msg))
    return out


# ---------------------------------------------------------------------------
# 2. Surrogate Scrubbing & Tool-Name / JSON-Args Repair
# ---------------------------------------------------------------------------

def sanitize_surrogates(text: str) -> str:
    """Replace lone UTF-16 surrogate code points with U+FFFD (O(1) ASCII fast path)."""
    if text.isascii():
        return text
    return _SURROGATE_RE.sub("\ufffd", text)


def _sanitize_structure(payload: Any, fix: Callable[[str], str]) -> Any:
    """Return a copy-safe structure with ``fix`` applied to every string leaf."""
    if isinstance(payload, str):
        return fix(payload)
    if isinstance(payload, dict):
        return {k: _sanitize_structure(v, fix) for k, v in payload.items()}
    if isinstance(payload, list):
        return [_sanitize_structure(v, fix) for v in payload]
    return payload


def coerce_tool_name(name: Any, fallback: str = "invalid_tool_call") -> str:
    """Coerce a *replayed* tool name to ``^[A-Za-z0-9_-]{1,64}$`` (cache-safe identity)."""
    if not isinstance(name, str):
        return fallback
    if _VALID_TOOL_NAME_RE.fullmatch(name):
        return name
    coerced = re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_-]", "_", name.strip())).strip("_")
    return coerced[:64] or fallback


def _loads_ok(text: str) -> bool:
    try:
        json.loads(text)
        return True
    except (json.JSONDecodeError, TypeError, ValueError):
        return False


def _rebalance_json_closers(raw: str) -> str | None:
    """String-aware JSON bracket/brace closer rebalancer (from hermes-agent)."""
    out: list[str] = []
    stack: list[str] = []
    in_string = False
    i, n = 0, len(raw)
    while i < n:
        ch = raw[i]
        if in_string:
            if ch == "\\":
                out.append(raw[i : i + 2])
                i += 2
                continue
            if ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in _JSON_CLOSERS:
            stack.append(ch)
        elif ch in "}]" and ch in (_JSON_CLOSERS[o] for o in stack):
            while _JSON_CLOSERS[stack[-1]] != ch:
                out.append(_JSON_CLOSERS[stack.pop()])
            stack.pop()
        out.append(ch)
        i += 1
    if in_string:
        return None
    return "".join(out) + "".join(_JSON_CLOSERS[ch] for ch in reversed(stack))


def _escape_control_chars_in_json_strings(raw: str) -> str:
    out: list[str] = []
    in_string = False
    i = 0
    while i < len(raw):
        ch = raw[i]
        if in_string and ch == "\\" and i + 1 < len(raw):
            out.append(raw[i : i + 2])
            i += 2
            continue
        if ch == '"':
            in_string = not in_string
        out.append(f"\\u{ord(ch):04x}" if in_string and ord(ch) < 0x20 else ch)
        i += 1
    return "".join(out)


def repair_tool_call_arguments(raw_args: Any, tool_name: str = "?") -> str:
    """Repair malformed tool_call JSON arguments; returns ``"{}"`` if unrepairable."""
    if isinstance(raw_args, dict):
        return json.dumps(raw_args, ensure_ascii=False, separators=(",", ":"))
    if raw_args is None:
        return "{}"
    raw_stripped = str(raw_args).strip()
    if not raw_stripped or raw_stripped == "None":
        return "{}"

    # Fast path: valid JSON (or literal control chars accepted with strict=False).
    try:
        parsed = json.loads(raw_stripped, strict=False)
        if not isinstance(parsed, dict):
            parsed = {"value": parsed}
        return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
    except (json.JSONDecodeError, TypeError, ValueError):
        pass

    # Strip trailing commas, rebalance closers, trim excess closers.
    fixed = re.sub(r",\s*([}\]])", r"\1", raw_stripped)
    fixed = _rebalance_json_closers(fixed) or fixed
    for _ in range(50):
        if _loads_ok(fixed) or not (
            (fixed.endswith("}") and fixed.count("}") > fixed.count("{"))
            or (fixed.endswith("]") and fixed.count("]") > fixed.count("["))
        ):
            break
        fixed = fixed[:-1]

    if _loads_ok(fixed):
        logger.debug("Repaired malformed tool_call args for %s", tool_name)
        return fixed

    escaped = _escape_control_chars_in_json_strings(fixed)
    if escaped != fixed and _loads_ok(escaped):
        return escaped

    logger.warning("Unrepairable tool_call args for %s -> {}", tool_name)
    return "{}"


# ---------------------------------------------------------------------------
# 3. Tool-Call ID Normalization & Replay Repair
# ---------------------------------------------------------------------------

def normalize_tool_call_id(raw_id: Any, fallback_seed: str = "call") -> str:
    """Normalize composite IDs (``id|sig``), empty IDs, and illegal characters."""
    if isinstance(raw_id, str) and "|" in raw_id:
        raw_id = raw_id.split("|", 1)[0]
    text = str(raw_id or "").strip()
    if not text:
        digest = hashlib.sha1(fallback_seed.encode("utf-8", errors="ignore")).hexdigest()[:10]
        return f"call_{digest}"
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", text)
    cleaned = cleaned[:64] if len(cleaned) > 64 else cleaned
    return cleaned or "call_1"


def uniquify_tool_call_ids(
    tool_calls: list[dict[str, Any]],
    *,
    taken: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Return new tool_call dicts with session-unique, normalized IDs.

    Prevents cross-turn collisions when providers reuse ``call_0`` / ``call_1``.
    """
    used = set(taken) if taken else set()
    out: list[dict[str, Any]] = []
    for idx, tc in enumerate(tool_calls):
        if not isinstance(tc, dict):
            continue
        tc_copy = copy.deepcopy(tc)
        fn = tc_copy.get("function") or {}
        base_id = normalize_tool_call_id(
            tc_copy.get("id") or tc_copy.get("call_id"),
            fallback_seed=f"{fn.get('name', 'tool')}_{idx}",
        )
        candidate = base_id
        suffix = 2
        while candidate in used:
            tail = f"_{suffix}"
            candidate = base_id[: max(1, 64 - len(tail))] + tail
            suffix += 1
        used.add(candidate)
        tc_copy["id"] = candidate
        if "type" not in tc_copy:
            tc_copy["type"] = "function"
        out.append(tc_copy)
    return out


def strip_interrupted_and_dangling_tool_tails(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Drop trailing unanswered ``assistant(tool_calls)`` and orphan leading ``tool`` rows."""
    cleaned = [dict(m) for m in messages if isinstance(m, dict)]
    while cleaned and cleaned[0].get("role") == "tool":
        cleaned.pop(0)
    while cleaned:
        last = cleaned[-1]
        if last.get("role") == "assistant" and last.get("tool_calls"):
            cleaned.pop()
            continue
        break
    return cleaned


def sanitize_api_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Repair orphaned/colliding/malformed tool_call <-> tool pairs on a copy of ``messages``.

    Guarantees that any sequence emitted by Model A can be replayed safely to Model B:
    1. Drops invalid roles and empty ``tool_calls: []`` arrays.
    2. Coerces invalid replayed tool names and repairs malformed JSON arguments.
    3. Uniquifies colliding tool_call IDs (e.g., repeated ``call_0`` across turns)
       while keeping each paired ``role == "tool"`` message synced.
    4. Positionally pairs ``tool`` results if IDs drifted across providers.
    5. Synthesizes an explicit stub result for any unmatched ``assistant.tool_calls``
       entry (prevents HTTP 400 on strict OpenAI / Gemini / Anthropic routes).
    6. Drops orphan ``tool`` messages that lack a preceding ``assistant.tool_calls``.
    7. Realigns ``tool.name`` to match its paired ``tool_call.function.name``.
    8. Scrubs lone UTF-16 surrogates recursively.
    """
    if not messages:
        return []

    out: list[dict[str, Any]] = []
    taken_ids: set[str] = set()
    i = 0
    n = len(messages)

    while i < n:
        raw = messages[i]
        if not isinstance(raw, dict):
            i += 1
            continue
        role = raw.get("role")
        if role not in _VALID_ROLES:
            i += 1
            continue

        msg = copy.deepcopy(raw)

        # Standalone orphan tool message with no preceding assistant(tool_calls).
        if role == "tool":
            i += 1
            continue

        if role == "assistant":
            raw_calls = msg.get("tool_calls")
            if raw_calls is not None and (not isinstance(raw_calls, list) or len(raw_calls) == 0):
                msg.pop("tool_calls", None)
                raw_calls = None

            if raw_calls:
                repaired_calls: list[dict[str, Any]] = []
                for idx, tc in enumerate(raw_calls):
                    if not isinstance(tc, dict):
                        continue
                    fn_raw = tc.get("function") if isinstance(tc.get("function"), dict) else {}
                    fn_name = coerce_tool_name(fn_raw.get("name"))
                    fn_args = repair_tool_call_arguments(fn_raw.get("arguments"), fn_name)
                    new_tc = {**tc, "type": "function", "function": {"name": fn_name, "arguments": fn_args}}
                    # Ensure normalized, session-unique ID.
                    base_id = normalize_tool_call_id(
                        tc.get("id") or tc.get("call_id"),
                        fallback_seed=f"{i}_{idx}_{fn_name}",
                    )
                    orig_id = str(tc.get("id") or tc.get("call_id") or "")
                    uid = base_id
                    suffix = 2
                    while uid in taken_ids:
                        tail = f"_{suffix}"
                        uid = base_id[: max(1, 64 - len(tail))] + tail
                        suffix += 1
                    taken_ids.add(uid)
                    new_tc["id"] = uid
                    new_tc["_orig_id"] = orig_id
                    repaired_calls.append(new_tc)

                if not repaired_calls:
                    msg.pop("tool_calls", None)
                    if msg.get("content") not in (None, ""):
                        out.append(msg)
                    i += 1
                    continue

                # Gather immediately following tool result messages.
                j = i + 1
                following_tools: list[dict[str, Any]] = []
                while j < n and isinstance(messages[j], dict) and messages[j].get("role") == "tool":
                    following_tools.append(copy.deepcopy(messages[j]))
                    j += 1

                # Match results to calls: first by original ID, then positionally.
                by_orig: dict[str, dict[str, Any]] = {}
                unmatched_tools: list[dict[str, Any]] = []
                for tm in following_tools:
                    tid = str(tm.get("tool_call_id") or "")
                    tid_norm = normalize_tool_call_id(tid) if tid else ""
                    matched_key = None
                    for rc in repaired_calls:
                        if rc["id"] in by_orig:
                            continue
                        if tid and (tid == rc["_orig_id"] or tid_norm == rc["id"] or tid == rc["id"]):
                            matched_key = rc["id"]
                            break
                    if matched_key:
                        by_orig[matched_key] = tm
                    else:
                        unmatched_tools.append(tm)

                # Fill any remaining calls positionally from unmatched results.
                for rc in repaired_calls:
                    if rc["id"] not in by_orig and unmatched_tools:
                        by_orig[rc["id"]] = unmatched_tools.pop(0)

                # Finalize assistant message (drop internal _orig_id).
                clean_calls = []
                for rc in repaired_calls:
                    clean_tc = {k: v for k, v in rc.items() if k != "_orig_id"}
                    clean_calls.append(clean_tc)
                msg["tool_calls"] = clean_calls
                out.append(msg)

                # Emit paired tool results in exact call order (synthesizing stub if missing).
                for rc in clean_calls:
                    cid = rc["id"]
                    cname = rc["function"]["name"]
                    tm = by_orig.get(cid)
                    if tm is None:
                        out.append(
                            {
                                "role": "tool",
                                "tool_call_id": cid,
                                "name": cname,
                                "content": json.dumps(
                                    {"ok": False, "error": "Tool result unavailable from prior turn."}
                                ),
                            }
                        )
                    else:
                        tcontent = tm.get("content")
                        if not isinstance(tcontent, str):
                            tcontent = json.dumps(tcontent, ensure_ascii=False)
                        tm["tool_call_id"] = cid
                        tm["name"] = cname
                        tm["content"] = tcontent
                        out.append(tm)

                i = j
                continue

            # Empty non-final assistant message: preserve only if it's the final item.
            content = msg.get("content")
            if (content is None or (isinstance(content, str) and not content.strip())) and i < n - 1:
                i += 1
                continue

        out.append(msg)
        i += 1

    # Scrub lone surrogates across the resulting list.
    return _sanitize_structure(out, sanitize_surrogates)


# ---------------------------------------------------------------------------
# 4. Tools-Free History Flattening (from hermes-agent/agent/tool_history_as_text.py)
# ---------------------------------------------------------------------------

def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part
            if isinstance(part, str)
            else (part.get("text") or "")
            if isinstance(part, dict) and part.get("type") in (None, "text")
            else "[non-text content]"
            for part in content
        )
    return "" if content is None else str(content)


def tool_history_for_request(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    tool_choice: Any = None,
) -> list[dict[str, Any]]:
    """Convert ``tool_calls`` and ``role=tool`` rows to assistant text when no tools are sent."""
    if tools and tool_choice != "none":
        return messages
    if not any(m.get("role") == "tool" or m.get("tool_calls") for m in messages):
        return messages
    out: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role")
        if role == "tool":
            out.append(
                {
                    "role": "assistant",
                    "content": f"[Tool result {msg.get('name') or msg.get('tool_call_id') or ''}]: {_text_of(msg.get('content'))}",
                }
            )
        elif role == "assistant" and msg.get("tool_calls"):
            calls = "\n".join(
                f"  {(tc.get('function') or {}).get('name') or 'tool'}({(tc.get('function') or {}).get('arguments') or ''})"
                for tc in msg["tool_calls"]
                if isinstance(tc, dict)
            )
            text = _text_of(msg.get("content"))
            rewritten = {k: v for k, v in msg.items() if k != "tool_calls"}
            rewritten["content"] = (text + "\n" if text else "") + f"[Tool calls:\n{calls}\n]"
            out.append(rewritten)
        else:
            out.append(msg)
    return out


# ---------------------------------------------------------------------------
# 5. Route-Aware Wire Projection
# ---------------------------------------------------------------------------

def _needs_reasoning_content_echo(provider_name: str, model: str) -> bool:
    """True only for DeepSeek / thinking routes that require echoing reasoning_content."""
    m = (model or "").lower()
    p = (provider_name or "").lower()
    return "deepseek-reasoner" in m or ("deepseek" in m and ("r1" in m or "v4" in m)) or p == "deepseek"


def should_merge_system_messages(provider_name: str, model: str, base_url: str = "") -> bool:
    """Merge multiple leading system messages for strict single-system routes."""
    m = (model or "").lower()
    b = (base_url or "").lower()
    if "api.groq.com" in b:
        return True
    if provider_name == "openrouter" and any(
        tok in m for tok in ("anthropic/", "claude", "mistral", "gemma", "qwen", "deepseek", "llama")
    ):
        return True
    return False


def _merge_leading_system_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse consecutive leading ``system`` messages into one separated by blank lines."""
    sys_parts: list[str] = []
    idx = 0
    while idx < len(messages) and messages[idx].get("role") == "system":
        content = messages[idx].get("content")
        if isinstance(content, str) and content.strip():
            sys_parts.append(content.strip())
        idx += 1
    if len(sys_parts) <= 1:
        return messages
    merged = [{"role": "system", "content": "\n\n---\n\n".join(sys_parts)}]
    return [*merged, *messages[idx:]]


def project_messages_for_route(
    messages: list[dict[str, Any]],
    *,
    profile: Any,
    model: str,
    base_url: str = "",
    tools: list[dict[str, Any]] | None = None,
    annotate_timestamps: bool = True,
    merge_system: bool | None = None,
) -> list[dict[str, Any]]:
    """Sanitize, timestamp-annotate, and project messages for the active provider/model.

    Caller-owned canonical history is NEVER mutated.
    """
    working = annotate_message_timestamps(messages) if annotate_timestamps else [dict(m) for m in messages]
    working = sanitize_api_messages(working)
    working = tool_history_for_request(working, tools)

    provider_name = str(getattr(profile, "name", "") or "")
    keep_sigs = bool(
        getattr(profile, "replays_tool_call_signatures", False)
        and profile.replays_function_thought_signature(model=model, base_url=base_url)
    )
    keep_reasoning = _needs_reasoning_content_echo(provider_name, model)

    projected: list[dict[str, Any]] = []
    for msg in working:
        clean = {k: v for k, v in msg.items() if k not in _INTERNAL_MESSAGE_KEYS}
        if not keep_reasoning:
            clean.pop("reasoning_content", None)
            clean.pop("reasoning", None)
            clean.pop("reasoning_details", None)

        if clean.get("role") == "assistant" and isinstance(clean.get("tool_calls"), list):
            new_calls: list[dict[str, Any]] = []
            for tc in clean["tool_calls"]:
                if not isinstance(tc, dict):
                    continue
                tc_copy = {k: v for k, v in tc.items() if k not in _FOREIGN_TOOL_CALL_FIELDS}
                if not keep_sigs:
                    tc_copy.pop("extra_content", None)
                    fn = tc_copy.get("function")
                    if isinstance(fn, dict) and ("thought_signature" in fn or "thoughtSignature" in fn):
                        tc_copy["function"] = {
                            k: v
                            for k, v in fn.items()
                            if k not in ("thought_signature", "thoughtSignature")
                        }
                new_calls.append(tc_copy)
            clean["tool_calls"] = new_calls

        projected.append(clean)

    do_merge = (
        merge_system
        if merge_system is not None
        else should_merge_system_messages(provider_name, model, base_url)
    )
    if do_merge:
        projected = _merge_leading_system_messages(projected)

    return projected


# ---------------------------------------------------------------------------
# 6. Cross-Provider JSON Schema Normalization (Pydantic v2 -> Strict Providers)
# ---------------------------------------------------------------------------

def _inline_refs(node: Any, defs: dict[str, Any], _depth: int = 0) -> Any:
    if _depth > 12:
        return node
    if isinstance(node, list):
        return [_inline_refs(item, defs, _depth + 1) for item in node]
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if isinstance(ref, str):
        for prefix in ("#/$defs/", "#/definitions/"):
            if ref.startswith(prefix):
                key = ref[len(prefix) :]
                if key in defs:
                    resolved = _inline_refs(copy.deepcopy(defs[key]), defs, _depth + 1)
                    if isinstance(resolved, dict):
                        siblings = {k: v for k, v in node.items() if k != "$ref"}
                        resolved.update(siblings)
                    return resolved
    return {k: _inline_refs(v, defs, _depth + 1) for k, v in node.items() if k not in ("$defs", "definitions")}


def _repair_schema_node(node: Any) -> Any:
    if isinstance(node, list):
        return [_repair_schema_node(item) for item in node]
    if not isinstance(node, dict):
        return node

    repaired: dict[str, Any] = {}
    for key, value in node.items():
        if key in ("title", "$defs", "definitions"):
            continue
        if key in _SCHEMA_MAP_KEYS and isinstance(value, dict):
            repaired[key] = {sk: _repair_schema_node(sv) for sk, sv in value.items()}
        elif (key in _SCHEMA_LIST_KEYS and isinstance(value, list)) or (
            key in _SCHEMA_NODE_KEYS and isinstance(value, dict)
        ):
            repaired[key] = _repair_schema_node(value)
        else:
            repaired[key] = value

    # Flatten Pydantic v2 optional unions: anyOf: [{"type": "string"}, {"type": "null"}] -> {"type": "string"}.
    if "anyOf" in repaired and isinstance(repaired["anyOf"], list):
        repaired.pop("type", None)
        non_null = [
            b for b in repaired["anyOf"] if isinstance(b, dict) and b.get("type") != "null"
        ]
        if len(non_null) == 1:
            merged = {k: v for k, v in repaired.items() if k not in ("anyOf", "default")}
            # Keep default only if non-null.
            if repaired.get("default") is not None:
                merged["default"] = repaired["default"]
            merged_child = dict(non_null[0])
            # Preserve parent description if child doesn't carry one.
            if "description" in merged and "description" not in merged_child:
                merged_child["description"] = merged["description"]
            merged.update(merged_child)
            repaired = merged
        elif non_null:
            repaired["anyOf"] = non_null

    # Strip non-standard null defaults that some strict endpoints reject.
    if repaired.get("default") is None and "default" in repaired:
        repaired.pop("default", None)

    repaired.pop("nullable", None)

    # Ensure scalar enum arrays exclude null / empty string.
    if isinstance(repaired.get("enum"), list) and repaired.get("type") in _SCALAR_TYPES:
        cleaned_enum = [v for v in repaired["enum"] if v is not None and v != ""]
        if cleaned_enum:
            repaired["enum"] = cleaned_enum
        else:
            repaired.pop("enum", None)

    # Ensure missing type gets inferred sensibly.
    if "type" not in repaired and "anyOf" not in repaired and "oneOf" not in repaired:
        if "properties" in repaired:
            repaired["type"] = "object"
        elif "items" in repaired:
            repaired["type"] = "array"
        elif isinstance(repaired.get("enum"), list) and repaired["enum"]:
            sample = repaired["enum"][0]
            if isinstance(sample, bool):
                repaired["type"] = "boolean"
            elif isinstance(sample, int):
                repaired["type"] = "integer"
            elif isinstance(sample, float):
                repaired["type"] = "number"
            else:
                repaired["type"] = "string"

    # Guarantee every object schema carries a pruned `required` array.
    if repaired.get("type") == "object":
        props = repaired.get("properties")
        if not isinstance(props, dict):
            repaired["properties"] = {}
            props = repaired["properties"]
        req = repaired.get("required")
        if isinstance(req, list):
            repaired["required"] = [r for r in req if r in props]
        else:
            repaired["required"] = []

    return repaired


def normalize_tool_schemas(
    schemas: list[dict[str, Any]] | None,
) -> list[dict[str, Any]] | None:
    """Normalize Pydantic v2 OpenAI function schemas for universal provider compatibility."""
    if not schemas:
        return schemas
    normalized: list[dict[str, Any]] = []
    for schema in schemas:
        if not isinstance(schema, dict):
            continue
        sc = copy.deepcopy(schema)
        fn = sc.get("function")
        if isinstance(fn, dict) and isinstance(fn.get("parameters"), dict):
            params = fn["parameters"]
            defs = {}
            if isinstance(params.get("$defs"), dict):
                defs.update(params["$defs"])
            if isinstance(params.get("definitions"), dict):
                defs.update(params["definitions"])
            if defs:
                params = _inline_refs(params, defs)
            fn["parameters"] = _repair_schema_node(params)
        normalized.append(sc)
    return normalized
