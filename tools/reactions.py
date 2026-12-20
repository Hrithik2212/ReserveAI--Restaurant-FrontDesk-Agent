"""Policy-gated reaction / tapback MCP tool for web & Photon iMessage."""

from __future__ import annotations

import re
from typing import Any

from agent.prompts.policy import is_valid_emoji
from db import get_conn
from .common import err_response, is_uuid, ok_response

REACTION_MAP: dict[str, tuple[str, str]] = {
    "love": ("love", "❤️"),
    "heart": ("love", "❤️"),
    "❤️": ("love", "❤️"),
    "❤": ("love", "❤️"),
    "like": ("like", "👍"),
    "ack": ("like", "👍"),
    "thumbs_up": ("like", "👍"),
    "👍": ("like", "👍"),
    "fire": ("fire", "🔥"),
    "hype": ("fire", "🔥"),
    "🔥": ("fire", "🔥"),
    "laugh": ("laugh", "😂"),
    "haha": ("laugh", "😂"),
    "😂": ("laugh", "😂"),
    "emphasize": ("emphasize", "‼️"),
    "!!": ("emphasize", "‼️"),
    "‼️": ("emphasize", "‼️"),
    "question": ("question", "❓"),
    "?": ("question", "❓"),
    "❓": ("question", "❓"),
}

ALLERGY_RE = re.compile(r"\b(allerg\w*|anaphyl\w*|epipen|can't breathe|hospital|celiac|swollen)\b", re.I)
COMPLAINT_RE = re.compile(r"\b(disappointed|terrible|cold pizza|lukewarm|worst|awful|refund|unacceptable|complaint|wait\w*\s+2\d|wait\w*\s+3\d)\b", re.I)
CALM_KEYS = {"like", "ack", "question"}
PLAYFUL_KEYS = {"love", "fire", "laugh", "emphasize"}


def _log_blocked(cur, message_id: str, actor: str, rkey: str, emoji: str, channel: str, reason: str, policy_note: str) -> None:
    cur.execute(
        """
        INSERT INTO message_reactions (message_id, actor, reaction_key, emoji, channel, reason, blocked_by_policy, policy_note)
        VALUES (%s, %s, %s, %s, %s, %s, TRUE, %s)
        ON CONFLICT (message_id, actor) DO UPDATE SET
            reaction_key = EXCLUDED.reaction_key,
            emoji = EXCLUDED.emoji,
            channel = EXCLUDED.channel,
            reason = EXCLUDED.reason,
            blocked_by_policy = TRUE,
            policy_note = EXCLUDED.policy_note,
            updated_at = NOW()
        """,
        (message_id, actor, rkey, emoji, channel, reason, policy_note),
    )


def react_to_message(
    message_id: str,
    reaction: str,
    action: str = "set",
    actor: str = "agent",
    channel: str = "web",
    reason: str = "",
) -> dict[str, Any]:
    """Set or remove a tapback reaction with hard Support Mode, allergy, & affinity guardrails."""
    if not is_uuid(message_id):
        return err_response(f"Invalid message_id UUID: {message_id}")

    act = action.lower().strip()
    if act not in ("set", "remove"):
        return err_response("action must be 'set' or 'remove'")
    who = actor.lower().strip()
    if who not in ("agent", "user"):
        return err_response("actor must be 'agent' or 'user'")

    if act == "remove":
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM message_reactions WHERE message_id = %s AND actor = %s", (message_id, who))
                cur.execute("UPDATE messages SET tapback = NULL WHERE id = %s", (message_id,))
        return ok_response(
            {"applied": True, "action": "remove", "message_id": message_id, "blocked_by_policy": False},
            thought_note="Removed tapback reaction.",
        )

    raw = (reaction or "").strip()
    mapped = REACTION_MAP.get(raw.lower()) or REACTION_MAP.get(raw)
    if mapped:
        rkey, emoji = mapped
    elif is_valid_emoji(raw):
        rkey, emoji = "custom", raw
    else:
        return err_response(
            f"Unsupported reaction '{reaction}'. Pass any Unicode emoji (or shorthand love/like/fire/laugh/emphasize/question)."
        )

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT m.id::text AS id, m.conversation_id, m.mode AS msg_mode, m.text, m.sentiment,
                       c.mode AS conv_mode, c.user_id,
                       COALESCE(pc.emoji_affinity, 0.35) AS emoji_affinity
                FROM messages m
                JOIN conversations c ON c.id = m.conversation_id
                LEFT JOIN peer_cards pc ON pc.user_id = c.user_id
                WHERE m.id = %s
                """,
                (message_id,),
            )
            msg = cur.fetchone()
            if not msg:
                return err_response(f"Message not found: {message_id}")

            # Policy gates apply to agent-initiated reactions (user reactions are always recorded).
            if who == "agent":
                text = msg.get("text") or ""
                if msg["msg_mode"] == "support" or msg["conv_mode"] == "support":
                    note = "Blocked: reactions disabled in SUPPORT_MODE."
                    _log_blocked(cur, message_id, who, rkey, emoji, channel, reason, note)
                    return ok_response({"applied": False, "blocked_by_policy": True, "policy_note": note, "emoji": emoji}, thought_note=note)

                cur.execute(
                    """
                    SELECT COUNT(*) AS cnt FROM support_tickets
                    WHERE user_id = %s AND status IN ('OPEN', 'ESCALATED') AND severity IN ('high', 'critical')
                    """,
                    (msg["user_id"],),
                )
                if cur.fetchone()["cnt"] > 0:
                    note = "Blocked: guest has an open high-severity support ticket."
                    _log_blocked(cur, message_id, who, rkey, emoji, channel, reason, note)
                    return ok_response({"applied": False, "blocked_by_policy": True, "policy_note": note, "emoji": emoji}, thought_note=note)

                if msg.get("sentiment") == "negative" or COMPLAINT_RE.search(text):
                    note = "Blocked: reactions suppressed on complaints/negative sentiment."
                    _log_blocked(cur, message_id, who, rkey, emoji, channel, reason, note)
                    return ok_response({"applied": False, "blocked_by_policy": True, "policy_note": note, "emoji": emoji}, thought_note=note)

                if ALLERGY_RE.search(text):
                    note = "Blocked: reactions suppressed on allergy/safety messages."
                    _log_blocked(cur, message_id, who, rkey, emoji, channel, reason, note)
                    return ok_response({"applied": False, "blocked_by_policy": True, "policy_note": note, "emoji": emoji}, thought_note=note)

                if float(msg["emoji_affinity"]) < 0.20 and rkey not in CALM_KEYS:
                    note = f"Blocked: user emoji_affinity={float(msg['emoji_affinity']):.2f} < 0.20 (only calm 'like' allowed)."
                    _log_blocked(cur, message_id, who, rkey, emoji, channel, reason, note)
                    return ok_response({"applied": False, "blocked_by_policy": True, "policy_note": note, "emoji": emoji}, thought_note=note)

            cur.execute(
                """
                INSERT INTO message_reactions (message_id, actor, reaction_key, emoji, channel, reason, blocked_by_policy, policy_note)
                VALUES (%s, %s, %s, %s, %s, %s, FALSE, NULL)
                ON CONFLICT (message_id, actor) DO UPDATE SET
                    reaction_key = EXCLUDED.reaction_key,
                    emoji = EXCLUDED.emoji,
                    channel = EXCLUDED.channel,
                    reason = EXCLUDED.reason,
                    blocked_by_policy = FALSE,
                    policy_note = NULL,
                    updated_at = NOW()
                RETURNING id::text AS id
                """,
                (message_id, who, rkey, emoji, channel, reason),
            )
            rxn_id = cur.fetchone()["id"]
            cur.execute("UPDATE messages SET tapback = %s WHERE id = %s", (emoji, message_id))

            # User tapbacks nudge emoji_affinity upward gently.
            if who == "user":
                cur.execute(
                    "UPDATE peer_cards SET emoji_affinity = LEAST(1.0, emoji_affinity + 0.05), updated_at = NOW() WHERE user_id = %s",
                    (msg["user_id"],),
                )

    return ok_response(
        {
            "applied": True,
            "blocked_by_policy": False,
            "reaction_id": rxn_id,
            "message_id": message_id,
            "reaction_key": rkey,
            "emoji": emoji,
            "channel": channel,
            "actor": who,
        },
        thought_note=f"Added {emoji} ({rkey}) tapback reaction on {channel}.",
    )
