"""Two-stage output humanizer for GoodFoods Hearth.

Stage 1 (always runs, ~0 ms, deterministic):
- Strips leaked code fences, JSON blocks, internal tags/mode/tool names
- Strips markdown walls on ``imessage`` channels
- Detects banned AI/corporate slop phrases
- Enforces emoji cap (0 in ``support`` mode or allergy/safety turns)
- Splits replies into concise SMS/iMessage-friendly bubbles (max 3)

Stage 2 (conditional, runs ONLY if Stage 1 flags slop/formatting violations
and an ``llm_client`` is supplied):
- Rewrites via ``agent/prompts/humanizer_rewrite.md``
- Runs ``verify_fact_preservation`` to guarantee booking/ticket codes, prices,
  times, dates, URLs, and dietary caution markers survive verbatim; otherwise
  falls back cleanly to the Stage 1 sanitized draft.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .context import load_humanizer_prompt
from .policy import (
    DEFAULT_LIMITS,
    EMOJI_RE,
    AgentMode,
    Channel,
    PolicyLimits,
    max_inline_emojis,
)

# Phrases that make replies sound like corporate AI slop.
BANNED_SLOP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("certainly", re.compile(r"\bcertainly!\s*", re.IGNORECASE)),
    ("of_course", re.compile(r"\bof course!\s*", re.IGNORECASE)),
    ("delighted_to_assist", re.compile(r"\bi(?:'d| would) be delighted to (?:assist|help)\b", re.IGNORECASE)),
    ("as_an_ai", re.compile(r"\bas an ai\b", re.IGNORECASE)),
    ("hope_finds_well", re.compile(r"\bi hope this (?:message )?finds you well\b", re.IGNORECASE)),
    ("dont_hesitate", re.compile(r"\b(?:please )?do(?:n't| not) hesitate to (?:reach out|contact|let me know)\b", re.IGNORECASE)),
    ("sincerely_apologize_inconvenience", re.compile(r"\bi sincerely apologize for (?:the|any) inconvenience(?: caused)?\b", re.IGNORECASE)),
    ("feedback_valuable", re.compile(r"\byour feedback is (?:very )?(?:valuable|important) to us\b", re.IGNORECASE)),
    ("thank_you_patience", re.compile(r"\bthank you for your patience and understanding\b", re.IGNORECASE)),
    ("please_rest_assured", re.compile(r"\bplease rest assured\b", re.IGNORECASE)),
)

# Internal terms that must never leak to guests.
INTERNAL_LEAK_RE = re.compile(
    r"\b(?:switch_mode|react_with_emoji|recall_memory|save_memory|"
    r"create_support_ticket|escalate_to_human|relay_staff_note|"
    r"generate_review_link|support mode|concierge mode|"
    r"completed_categories|pending_categories)\b",
    re.IGNORECASE,
)

FENCED_BLOCK_RE = re.compile(r"```[\s\S]*?```")
ECHOED_TIMESTAMP_PREFIX_RE = re.compile(
    r"\[\s*\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(?:\s*(?:[A-Z]{2,5}|[+-]\d{2}:?\d{2}))?\s*\]"
)
BOLD_MD_RE = re.compile(r"\*\*(.+?)\*\*")
HEADER_MD_RE = re.compile(r"(?m)^\s{0,3}#{1,6}\s+")
BULLET_MD_RE = re.compile(r"(?m)^\s*[-*•]\s+")

_LEAKED_JSON_KEYS = frozenset(
    {
        "card_hint",
        "tool_calls",
        "thought_note",
        "completed_categories",
        "pending_categories",
    }
)
_LEAKED_CARD_TYPES = frozenset(
    {
        "dish_carousel",
        "date_mcq",
        "confirm_mcq",
        "choice_mcq",
        "attachment_doc",
        "booking_pass",
        "google_review",
        "offer_card",
        "support_ticket",
    }
)


def _find_balanced_json_end(text: str, start: int) -> int | None:
    """Return exclusive end index of a balanced ``{...}`` JSON object starting at ``start``."""
    depth = 0
    in_string = False
    escaped = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return idx + 1
    return None


def _is_leaked_json_object(obj: Any) -> bool:
    if not isinstance(obj, dict) or not obj:
        return False
    if any(key in obj for key in _LEAKED_JSON_KEYS):
        return True
    if obj.get("type") in _LEAKED_CARD_TYPES:
        return True
    if "ok" in obj and ("data" in obj or "error" in obj):
        return True
    return len(obj) >= 2


def _strip_leaked_json_objects(text: str) -> tuple[str, bool]:
    """Remove bare top-level JSON objects starting at line boundaries."""
    parts: list[str] = []
    pos = 0
    changed = False
    n = len(text)

    while pos < n:
        match = re.search(r"(?m)^[ \t]*\{", text[pos:])
        if not match:
            parts.append(text[pos:])
            break
        obj_start = pos + match.end() - 1
        line_start = pos + match.start()
        end = _find_balanced_json_end(text, obj_start)
        if end is None:
            parts.append(text[pos : obj_start + 1])
            pos = obj_start + 1
            continue
        candidate = text[obj_start:end]
        try:
            parsed = json.loads(candidate)
        except (json.JSONDecodeError, TypeError, ValueError):
            parts.append(text[pos : obj_start + 1])
            pos = obj_start + 1
            continue
        if _is_leaked_json_object(parsed):
            parts.append(text[pos:line_start])
            changed = True
            # Also drop trailing horizontal whitespace/newline right after the JSON block.
            tail_pos = end
            while tail_pos < n and text[tail_pos] in " \t":
                tail_pos += 1
            if tail_pos < n and text[tail_pos] == "\n":
                tail_pos += 1
            pos = tail_pos
        else:
            parts.append(text[pos:end])
            pos = end

    if not changed:
        return text, False
    cleaned = re.sub(r"\n{3,}", "\n\n", "".join(parts)).strip()
    return cleaned, True

# Fact tokens that MUST survive any conditional rewrite verbatim.
FACT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:BK|TK)-[A-Z0-9]{4,}\b"),              # booking / ticket IDs
    re.compile(r"https?://\S+"),                             # review/maps URLs
    re.compile(r"(?:₹|Rs\.?\s*)\s?\d[\d,]*(?:\.\d+)?"),     # INR amounts
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),                   # ISO dates
    re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b"),          # 24h times (HH:MM)
)

CAUTION_MARKERS: tuple[str, ...] = (
    "cannot confirm",
    "can't confirm",
    "kitchen",
    "cross-contamination",
    "unsafe",
    "allergen",
    "allergy",
)


@dataclass(frozen=True)
class HumanizedOutput:
    bubbles: list[str]
    text: str
    violations_found: list[str] = field(default_factory=list)
    rewritten: bool = False
    fallback_used: bool = False
    dropped_facts: list[str] = field(default_factory=list)


def _strip_bracketed_timestamps(text: str) -> tuple[str, bool]:
    """Remove bracketed echoed timestamps anywhere in ``text`` and normalize spacing."""
    if not ECHOED_TIMESTAMP_PREFIX_RE.search(text):
        return text, False

    def _repl(match: re.Match[str]) -> str:
        start, end = match.span()
        prev_ch = text[start - 1] if start > 0 else ""
        next_ch = text[end] if end < len(text) else ""
        if (
            prev_ch
            and next_ch
            and not prev_ch.isspace()
            and not next_ch.isspace()
            and next_ch not in ".,!?;:)"
        ):
            return " "
        return ""

    cleaned = ECHOED_TIMESTAMP_PREFIX_RE.sub(_repl, text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"[ \t]+([.,!?;:])", r"\1", cleaned)
    cleaned = re.sub(r"(?m)^[ \t]+", "", cleaned)
    cleaned = re.sub(r"(?m)[ \t]+$", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip(), True


def _strip_excess_emojis(text: str, max_emojis: int) -> tuple[str, bool]:
    """Keep at most ``max_emojis`` emoji clusters; return ``(cleaned, changed)``."""
    if max_emojis < 0:
        max_emojis = 0
    seen = 0
    changed = False

    def _repl(match: re.Match[str]) -> str:
        nonlocal seen, changed
        seen += 1
        if seen <= max_emojis:
            return match.group(0)
        changed = True
        return ""

    out = EMOJI_RE.sub(_repl, text)
    if changed:
        out = re.sub(r"[ \t]{2,}", " ", out)
        out = re.sub(r"\s+([,.!?])", r"\1", out)
    return out.strip(), changed


def extract_required_facts(text: str) -> list[str]:
    """Extract critical tokens (IDs, URLs, INR prices, dates, times) for preservation checks."""
    found: list[str] = []
    seen: set[str] = set()
    for pat in FACT_PATTERNS:
        for m in pat.findall(text):
            norm = m.rstrip(".,);")
            if norm and norm not in seen:
                seen.add(norm)
                found.append(norm)
    return found


def verify_fact_preservation(original: str, rewritten: str) -> tuple[bool, list[str]]:
    """Verify every required fact token (and safety caution) survived verbatim."""
    missing: list[str] = []
    rewritten_norm = re.sub(r"\s+", " ", rewritten)
    for token in extract_required_facts(original):
        if token not in rewritten_norm:
            missing.append(token)

    orig_lower = original.lower()
    rew_lower = rewritten.lower()
    orig_has_caution = any(marker in orig_lower for marker in CAUTION_MARKERS)
    if orig_has_caution and not any(marker in rew_lower for marker in CAUTION_MARKERS):
        missing.append("dietary_safety_caution")

    return (len(missing) == 0), missing


def split_into_bubbles(
    text: str,
    *,
    limits: PolicyLimits = DEFAULT_LIMITS,
) -> list[str]:
    """Split text into natural mobile bubbles capped at ``max_bubbles``."""
    cleaned = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not cleaned:
        return []

    raw_parts = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    bubbles: list[str] = []
    for part in raw_parts:
        if len(part) <= limits.max_bubble_chars:
            bubbles.append(part)
            continue
        # Split long paragraphs along sentence boundaries.
        sentences = re.split(r"(?<=[.!?])\s+", part)
        buf = ""
        for sent in sentences:
            candidate = f"{buf} {sent}".strip() if buf else sent
            if len(candidate) <= limits.max_bubble_chars:
                buf = candidate
            else:
                if buf:
                    bubbles.append(buf)
                buf = sent
        if buf:
            bubbles.append(buf)

    if len(bubbles) > limits.max_bubbles:
        head = bubbles[: limits.max_bubbles - 1]
        tail = " ".join(bubbles[limits.max_bubbles - 1 :])
        bubbles = [*head, tail]
    return bubbles


def _deterministic_sanitize(
    text: str,
    *,
    mode: AgentMode,
    channel: Channel,
    emoji_cap: int,
    limits: PolicyLimits,
) -> tuple[str, list[str], bool]:
    """Run Stage 1 deterministic cleanup.

    Returns ``(sanitized_text, violations_found, needs_rewrite)``.
    """
    violations: list[str] = []
    needs_rewrite = False
    out = (text or "").strip()

    if FENCED_BLOCK_RE.search(out):
        violations.append("leaked_code_fence")
        out = FENCED_BLOCK_RE.sub("", out).strip()

    out, timestamp_stripped = _strip_bracketed_timestamps(out)
    if timestamp_stripped:
        violations.append("echoed_timestamp_prefix")

    out, json_stripped = _strip_leaked_json_objects(out)
    if json_stripped:
        violations.append("leaked_json_object")

    if INTERNAL_LEAK_RE.search(out):
        violations.append("internal_term_leak")
        needs_rewrite = True

    for label, pat in BANNED_SLOP_PATTERNS:
        if pat.search(out):
            violations.append(f"slop:{label}")
            needs_rewrite = True
            # Also lightly remove pure filler openers deterministically for fallback safety.
            if label in ("certainly", "of_course", "dont_hesitate"):
                out = pat.sub("", out).strip()

    # Markdown wall cleanup on iMessage/SMS-style channels.
    if channel == "imessage":
        if HEADER_MD_RE.search(out):
            violations.append("markdown_header")
            out = HEADER_MD_RE.sub("", out)
        if BOLD_MD_RE.search(out):
            violations.append("markdown_bold")
            out = BOLD_MD_RE.sub(r"\1", out)
        bullet_count = len(BULLET_MD_RE.findall(out))
        if bullet_count >= 3:
            violations.append("markdown_bullet_wall")
            needs_rewrite = True

    out, emoji_trimmed = _strip_excess_emojis(out, emoji_cap)
    if emoji_trimmed:
        violations.append("emoji_policy_trimmed")

    if len(out) > limits.max_bubble_chars * limits.max_bubbles:
        violations.append("too_verbose")
        needs_rewrite = True

    if mode == "support" and "writereview" in out.lower():
        violations.append("support_review_link_blocked")
        out = re.sub(r"https?://\S*writereview\S*", "", out, flags=re.IGNORECASE).strip()

    out = re.sub(r"[ \t]+\n", "\n", out)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out, violations, needs_rewrite


def humanize_reply(
    text: str,
    *,
    mode: AgentMode,
    channel: Channel = "web",
    emoji_affinity: float = 0.35,
    allergy_or_safety: bool = False,
    llm_client: Any = None,
    limits: PolicyLimits = DEFAULT_LIMITS,
) -> HumanizedOutput:
    """Apply Stage 1 deterministic cleanup + optional Stage 2 fact-safe rewrite."""
    emoji_cap = max_inline_emojis(
        mode,
        emoji_affinity,
        allergy_or_safety=allergy_or_safety,
        limits=limits,
    )
    sanitized, violations, needs_rewrite = _deterministic_sanitize(
        text,
        mode=mode,
        channel=channel,
        emoji_cap=emoji_cap,
        limits=limits,
    )

    rewritten_flag = False
    fallback_used = False
    dropped_facts: list[str] = []
    final_text = sanitized

    if needs_rewrite and llm_client is not None and sanitized:
        template = load_humanizer_prompt()
        prompt = template.format(
            channel=channel,
            mode=mode,
            max_emojis=emoji_cap,
            max_bubbles=limits.max_bubbles,
        )
        try:
            resp = llm_client.chat(
                [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": sanitized},
                ],
                None,
            )
            candidate = str(resp.get("content") or "").strip()
            if candidate:
                ok, missing = verify_fact_preservation(sanitized, candidate)
                if ok:
                    cand_clean, _, _ = _deterministic_sanitize(
                        candidate,
                        mode=mode,
                        channel=channel,
                        emoji_cap=emoji_cap,
                        limits=limits,
                    )
                    if cand_clean:
                        final_text = cand_clean
                        rewritten_flag = True
                else:
                    dropped_facts = missing
                    fallback_used = True
        except Exception:
            fallback_used = True

    # Safety fallback if stripping left an empty string.
    if not final_text:
        final_text = (
            "Sorry, I hit a snag on my end — mind sending that once more?"
            if mode == "support"
            else "Oops, missed that for a sec — mind resending?"
        )

    bubbles = split_into_bubbles(final_text, limits=limits)
    return HumanizedOutput(
        bubbles=bubbles,
        text="\n\n".join(bubbles),
        violations_found=violations,
        rewritten=rewritten_flag,
        fallback_used=fallback_used,
        dropped_facts=dropped_facts,
    )
