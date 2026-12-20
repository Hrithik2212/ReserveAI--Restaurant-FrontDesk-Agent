"""5. Policy-Gated Reaction / Tapback Tool Tests."""

from __future__ import annotations

from db import get_conn
from tools.reactions import react_to_message


def _make_temp_message(user_phone: str, conv_mode: str, msg_mode: str, text: str, sentiment: str | None = "positive") -> str:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE phone_or_handle = %s", (user_phone,))
            uid = cur.fetchone()["id"]
            cur.execute(
                """
                INSERT INTO conversations (user_id, thread_key, title, mode)
                VALUES (%s, 'tmp-rxn-' || gen_random_uuid()::text, 'Temp Rxn Test', %s)
                RETURNING id
                """,
                (uid, conv_mode),
            )
            cid = cur.fetchone()["id"]
            cur.execute(
                """
                INSERT INTO messages (conversation_id, sender, mode, text, sentiment)
                VALUES (%s, 'user', %s, %s, %s)
                RETURNING id::text AS id
                """,
                (cid, msg_mode, text, sentiment),
            )
            return cur.fetchone()["id"]


def _cleanup_msg(msg_id: str) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT conversation_id FROM messages WHERE id = %s", (msg_id,))
            row = cur.fetchone()
            if row:
                cur.execute("DELETE FROM conversations WHERE id = %s", (row["conversation_id"],))


def test_reaction_allowed_and_idempotent_on_positive_concierge_msg():
    mid = _make_temp_message("+919845011111", "concierge", "concierge", "Yes, confirm please!", "positive")
    try:
        r1 = react_to_message(mid, "love", channel="imessage", reason="booking confirmed")
        assert r1["ok"] and r1["data"]["applied"] is True and r1["data"]["emoji"] == "❤️"
        # Idempotent replace
        r2 = react_to_message(mid, "👍", channel="imessage", reason="update ack")
        assert r2["ok"] and r2["data"]["applied"] is True and r2["data"]["emoji"] == "👍"
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS c FROM message_reactions WHERE message_id = %s", (mid,))
                assert cur.fetchone()["c"] == 1
        rem = react_to_message(mid, "like", action="remove")
        assert rem["ok"] and rem["data"]["applied"] is True
    finally:
        _cleanup_msg(mid)


def test_reaction_blocked_in_support_mode():
    mid = _make_temp_message("+919845011111", "support", "support", "Thanks for checking on this", "neutral")
    try:
        r = react_to_message(mid, "love")
        assert r["ok"] and r["data"]["applied"] is False and r["data"]["blocked_by_policy"] is True
        assert "SUPPORT_MODE" in r["data"]["policy_note"]
    finally:
        _cleanup_msg(mid)


def test_reaction_blocked_when_open_high_severity_ticket_exists():
    # Divya (+919845066666) has open ESCALATED high-severity ticket TK-2049.
    mid = _make_temp_message("+919845066666", "concierge", "concierge", "Okay noted", "neutral")
    try:
        r = react_to_message(mid, "fire")
        assert r["ok"] and r["data"]["applied"] is False and r["data"]["blocked_by_policy"] is True
        assert "ticket" in r["data"]["policy_note"].lower()
    finally:
        _cleanup_msg(mid)


def test_reaction_blocked_on_allergy_and_complaint_text():
    m_allergy = _make_temp_message("+919845011111", "concierge", "concierge", "My friend has a severe nut allergy and carries an EpiPen", "neutral")
    m_complaint = _make_temp_message("+919845011111", "concierge", "concierge", "Our pizza arrived lukewarm and I am disappointed", "negative")
    try:
        ra = react_to_message(m_allergy, "fire")
        assert ra["ok"] and ra["data"]["blocked_by_policy"] is True
        rc = react_to_message(m_complaint, "love")
        assert rc["ok"] and rc["data"]["blocked_by_policy"] is True
    finally:
        _cleanup_msg(m_allergy)
        _cleanup_msg(m_complaint)


def test_low_emoji_affinity_blocks_playful_allows_calm_like():
    # Vikram (+919845055555) has emoji_affinity = 0.10.
    mid = _make_temp_message("+919845055555", "concierge", "concierge", "Confirming 13:00 Thursday.", "neutral")
    try:
        rp = react_to_message(mid, "fire")
        assert rp["ok"] and rp["data"]["blocked_by_policy"] is True
        assert "emoji_affinity" in rp["data"]["policy_note"]

        rl = react_to_message(mid, "like")
        assert rl["ok"] and rl["data"]["applied"] is True and rl["data"]["emoji"] == "👍"
    finally:
        _cleanup_msg(mid)


def test_arbitrary_unicode_emoji_persisted_and_invalid_rejected():
    mid = _make_temp_message("+919845011111", "concierge", "concierge", "Craving wood-fired pizza tonight!", "positive")
    try:
        for emoji in ("🍕", "🎉"):
            r = react_to_message(mid, emoji, channel="web", reason="food excitement")
            assert r["ok"] and r["data"]["applied"] is True
            assert r["data"]["emoji"] == emoji
            assert r["data"]["reaction_key"] == "custom"
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT tapback FROM messages WHERE id = %s", (mid,))
                    assert cur.fetchone()["tapback"] == emoji
                    cur.execute("SELECT reaction_key, emoji FROM message_reactions WHERE message_id = %s", (mid,))
                    row = cur.fetchone()
                    assert row["reaction_key"] == "custom" and row["emoji"] == emoji

        bad = react_to_message(mid, "not-an-emoji", channel="web", reason="invalid")
        assert not bad["ok"]
    finally:
        _cleanup_msg(mid)
