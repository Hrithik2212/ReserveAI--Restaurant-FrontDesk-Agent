"""Honcho-style guest & companion memory tools (exact vector scan + safe fallback)."""

from __future__ import annotations

from typing import Any

from pgvector import Vector

from db import get_conn
from retrieval.embeddings import EMBEDDING_DIM, EMBEDDING_MODEL, EmbeddingError, embed_text
from .common import err_response, is_uuid, ok_response, resolve_user, serialize_row


def recall_memory(
    user_id: str,
    query: str | None = None,
    top_k: int = 5,
    embed_fn=embed_text,
) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            uid = str(user["id"])

            cur.execute("SELECT * FROM peer_cards WHERE user_id = %s", (uid,))
            peer_card = cur.fetchone()

            retrieval_mode = "recency"
            if query:
                try:
                    qvec = embed_fn(query, task_type="RETRIEVAL_QUERY", dimensions=EMBEDDING_DIM)
                    cur.execute(
                        """
                        SELECT id::text AS id, subject, category, content, confidence, status,
                               created_at, 1.0 - (embedding <=> %s::vector) AS similarity
                        FROM memories
                        WHERE user_id = %s AND status = 'active' AND embedding IS NOT NULL
                        ORDER BY embedding <=> %s::vector ASC
                        LIMIT %s
                        """,
                        (Vector(qvec), uid, Vector(qvec), max(1, min(top_k, 20))),
                    )
                    mems = cur.fetchall()
                    if mems:
                        retrieval_mode = "vector"
                    else:
                        cur.execute(
                            """
                            SELECT id::text AS id, subject, category, content, confidence, status, created_at
                            FROM memories
                            WHERE user_id = %s AND status = 'active'
                            ORDER BY created_at DESC LIMIT %s
                            """,
                            (uid, max(1, min(top_k, 20))),
                        )
                        mems = cur.fetchall()
                except EmbeddingError:
                    cur.execute(
                        """
                        SELECT id::text AS id, subject, category, content, confidence, status, created_at
                        FROM memories
                        WHERE user_id = %s AND status = 'active'
                        ORDER BY (LOWER(content) LIKE LOWER(%s) OR LOWER(subject) LIKE LOWER(%s)) DESC,
                                 created_at DESC
                        LIMIT %s
                        """,
                        (uid, f"%{query}%", f"%{query}%", max(1, min(top_k, 20))),
                    )
                    mems = cur.fetchall()
                    retrieval_mode = "keyword_fallback"
            else:
                cur.execute(
                    """
                    SELECT id::text AS id, subject, category, content, confidence, status, created_at
                    FROM memories
                    WHERE user_id = %s AND status = 'active'
                    ORDER BY created_at DESC LIMIT %s
                    """,
                    (uid, max(1, min(top_k, 20))),
                )
                mems = cur.fetchall()

            cur.execute(
                """
                SELECT r.booking_code, v.name AS venue_name, r.booking_date, r.slot, r.party_size, r.status
                FROM reservations r
                JOIN venues v ON v.id = r.venue_id
                WHERE r.user_id = %s
                ORDER BY r.created_at DESC
                LIMIT 5
                """,
                (uid,),
            )
            recent_visits = [serialize_row(rv) for rv in cur.fetchall()]

    pc = serialize_row(peer_card) if peer_card else {}
    return ok_response(
        {
            "user": {"id": uid, "name": user["name"], "embers_points": user["embers_points"], "promo_opt_in": user["promo_opt_in"]},
            "peer_card": pc,
            "memories": [serialize_row(m) for m in mems],
            "recent_visits": recent_visits,
            "retrieval_mode": retrieval_mode,
        },
        thought_note=f"Loaded {user['name']}'s Peer Card + {len(mems)} active memor{'y' if len(mems)==1 else 'ies'} ({retrieval_mode}).",
    )


def save_memory(
    user_id: str,
    subject: str,
    category: str,
    content: str,
    confidence: float = 0.9,
    source_msg_id: str | None = None,
    embed_fn=embed_text,
) -> dict[str, Any]:
    if not content or not content.strip():
        return err_response("content cannot be empty")
    conf = max(0.0, min(1.0, float(confidence)))

    emb_vec = None
    emb_model = None
    try:
        emb_vec = Vector(embed_fn(content.strip(), task_type="RETRIEVAL_DOCUMENT", dimensions=EMBEDDING_DIM))
        emb_model = EMBEDDING_MODEL
    except EmbeddingError:
        pass

    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            uid = str(user["id"])
            cur.execute(
                """
                INSERT INTO memories (user_id, subject, category, content, embedding, embedding_model, confidence, status, source_msg_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'active', %s)
                RETURNING id::text AS id, subject, category, content, confidence, status, created_at
                """,
                (uid, subject.strip(), category.strip().lower(), content.strip(), emb_vec, emb_model, conf, source_msg_id),
            )
            row = serialize_row(cur.fetchone())
            cur.execute("UPDATE peer_cards SET updated_at = NOW() WHERE user_id = %s", (uid,))

    return ok_response(
        {"saved": True, "memory": row, "embedded": emb_vec is not None},
        thought_note=f"Saved {category} memory for '{subject}' (embedded={'yes' if emb_vec is not None else 'no'}).",
    )


def list_memories(
    user_id: str,
    include_inactive: bool = False,
) -> dict[str, Any]:
    """Return all stored memories and the Peer Card summary for a guest."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            uid = str(user["id"])

            if include_inactive:
                cur.execute(
                    """
                    SELECT id::text AS id, subject, category, content,
                           confidence, status, created_at
                    FROM memories
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    """,
                    (uid,),
                )
            else:
                cur.execute(
                    """
                    SELECT id::text AS id, subject, category, content,
                           confidence, status, created_at
                    FROM memories
                    WHERE user_id = %s AND status = 'active'
                    ORDER BY created_at DESC
                    """,
                    (uid,),
                )
            mems = [serialize_row(m) for m in cur.fetchall()]

            cur.execute("SELECT * FROM peer_cards WHERE user_id = %s", (uid,))
            peer_card = cur.fetchone()

    return ok_response(
        {
            "user_id": uid,
            "memories": mems,
            "peer_card": serialize_row(peer_card) if peer_card else {},
        }
    )


def delete_memory(user_id: str, memory_id: str) -> dict[str, Any]:
    """Permanently delete a single memory owned by the given user."""
    if not is_uuid(memory_id):
        return err_response(f"Invalid memory id: {memory_id}")

    with get_conn() as conn:
        with conn.cursor() as cur:
            user = resolve_user(cur, user_id)
            if not user:
                return err_response(f"Unknown user: {user_id}")
            uid = str(user["id"])

            cur.execute(
                """
                DELETE FROM memories
                WHERE id = %s AND user_id = %s
                RETURNING id::text AS id
                """,
                (memory_id, uid),
            )
            deleted = cur.fetchone()
            if not deleted:
                return err_response("Memory not found for this user")

            cur.execute("UPDATE peer_cards SET updated_at = NOW() WHERE user_id = %s", (uid,))

    return ok_response({"deleted": True, "id": deleted["id"]})
