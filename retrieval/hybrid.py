"""Two-tier hybrid menu search: category-chunk vector scan + item-level BM25 (RRF).

Falls back automatically to BM25-only (`retrieval_mode='bm25_fallback'`) on any
Gemini embedding API error, timeout, missing key, or when no chunk embeddings exist.
"""

from __future__ import annotations

import logging
from typing import Any

from pgvector import Vector

from db import get_conn
from .bm25 import get_bm25_index
from .embeddings import EMBEDDING_DIM, EmbeddingError, embed_text

logger = logging.getLogger(__name__)

RRF_K = 60


def _vector_search_chunks(query_vec: list[float], top_chunks: int = 4) -> list[dict[str, Any]]:
    """Exact cosine scan over 30 menu_chunks rows (no HNSW needed)."""
    vec = Vector(query_vec)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text AS id, chunk_key, category, menu_section, title,
                       item_ids, item_count,
                       1.0 - (embedding <=> %s::vector) AS similarity
                FROM menu_chunks
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> %s::vector ASC
                LIMIT %s
                """,
                (vec, vec, top_chunks),
            )
            return cur.fetchall()


def _bm25_search_chunks(query: str, top_chunks: int = 4) -> list[dict[str, Any]]:
    """Fallback chunk ranking via Postgres tsvector when embeddings are unavailable."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id::text AS id, chunk_key, category, menu_section, title,
                       item_ids, item_count,
                       ts_rank_cd(tsv, plainto_tsquery('english', %s)) AS similarity
                FROM menu_chunks
                WHERE tsv @@ plainto_tsquery('english', %s)
                ORDER BY similarity DESC
                LIMIT %s
                """,
                (query, query, top_chunks),
            )
            return cur.fetchall()


def hybrid_search_menu(
    query: str,
    *,
    limit: int = 8,
    top_chunks: int = 4,
    category: str | None = None,
    venue_slug: str | None = None,
    max_price: int | None = None,
    new_launch_only: bool = False,
    force_bm25: bool = False,
    embed_fn=embed_text,
) -> dict[str, Any]:
    """Run hybrid chunk-vector + BM25 search with RRF fusion and safe BM25 fallback."""
    bm25 = get_bm25_index()
    bm25_hits = bm25.search(
        query,
        limit=max(limit * 4, 25),
        category=category,
        venue_slug=venue_slug,
        max_price=max_price,
        new_launch_only=new_launch_only,
    )

    retrieval_mode = "hybrid"
    fallback_reason: str | None = None
    matched_chunks: list[dict[str, Any]] = []

    if force_bm25:
        retrieval_mode = "bm25_fallback"
        fallback_reason = "force_bm25_requested"
        matched_chunks = _bm25_search_chunks(query, top_chunks=top_chunks)
    else:
        try:
            qvec = embed_fn(query, task_type="RETRIEVAL_QUERY", dimensions=EMBEDDING_DIM)
            matched_chunks = _vector_search_chunks(qvec, top_chunks=top_chunks)
            if not matched_chunks:
                retrieval_mode = "bm25_fallback"
                fallback_reason = "no_chunk_embeddings_in_db"
                matched_chunks = _bm25_search_chunks(query, top_chunks=top_chunks)
        except EmbeddingError as exc:
            logger.warning("Embedding failed; falling back to BM25-only: %s", exc)
            retrieval_mode = "bm25_fallback"
            fallback_reason = str(exc)
            matched_chunks = _bm25_search_chunks(query, top_chunks=top_chunks)

    # Map item_code -> chunk rank (1-based) and best chunk similarity.
    chunk_rank_by_item: dict[str, int] = {}
    chunk_sim_by_item: dict[str, float] = {}
    if retrieval_mode == "hybrid":
        for rank, ch in enumerate(matched_chunks, start=1):
            for code in ch.get("item_ids") or []:
                if code not in chunk_rank_by_item:
                    chunk_rank_by_item[code] = rank
                    chunk_sim_by_item[code] = float(ch.get("similarity") or 0.0)

    # Collect candidate items from BM25 + top matched chunks (filtered cleanly).
    candidates: dict[str, dict[str, Any]] = {}
    bm25_rank_by_item: dict[str, int] = {}
    bm25_score_by_item: dict[str, float] = {}

    for rank, (item, score) in enumerate(bm25_hits, start=1):
        code = item["item_code"]
        candidates[code] = item
        bm25_rank_by_item[code] = rank
        bm25_score_by_item[code] = round(score, 4)

    # Add top-chunk items not already surfaced by BM25 (only in hybrid mode).
    if retrieval_mode == "hybrid" and matched_chunks:
        chunk_codes = list(chunk_rank_by_item.keys())
        missing = [c for c in chunk_codes if c not in candidates]
        if missing:
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT m.id::text AS id, m.item_code, m.chunk_id::text AS chunk_id,
                               c.chunk_key, m.name, m.category, m.subcategory, m.menu_section,
                               m.full_description, m.prep_and_kitchen_notes, m.price_inr, m.prices,
                               m.dietary, m.metadata_allergens, m.tags, m.recommended_add_on,
                               m.nutrition, m.outlets_scope, m.tax_note, m.image_url,
                               m.category_image_url, m.is_new_launch
                        FROM menu_items m
                        JOIN menu_chunks c ON c.id = m.chunk_id
                        WHERE m.item_code = ANY(%s)
                        ORDER BY m.item_code
                        """,
                        (missing,),
                    )
                    cat_filter = category.lower().strip() if category else None
                    slug_filter = venue_slug.lower().strip() if venue_slug else None
                    for item in cur.fetchall():
                        if cat_filter and cat_filter not in item["category"].lower():
                            continue
                        if slug_filter:
                            scope = item.get("outlets_scope")
                            if isinstance(scope, list) and slug_filter not in [s.lower() for s in scope]:
                                continue
                        if max_price is not None and item.get("price_inr") is not None and item["price_inr"] > max_price:
                            continue
                        if new_launch_only and not item.get("is_new_launch"):
                            continue
                        candidates[item["item_code"]] = item

    # Reciprocal Rank Fusion
    scored: list[dict[str, Any]] = []
    for code, item in candidates.items():
        rrf = 0.0
        if code in bm25_rank_by_item:
            rrf += 1.0 / (RRF_K + bm25_rank_by_item[code])
        if code in chunk_rank_by_item:
            rrf += 0.8 / (RRF_K + chunk_rank_by_item[code])
        scored.append({
            **item,
            "hybrid_score": round(rrf, 6),
            "bm25_score": bm25_score_by_item.get(code, 0.0),
            "chunk_similarity": round(chunk_sim_by_item.get(code, 0.0), 4),
            "age_restricted": "21+" if item["category"].startswith("Wine - ") else None,
        })

    scored.sort(key=lambda r: (r["hybrid_score"], r["bm25_score"], r["chunk_similarity"]), reverse=True)

    return {
        "query": query,
        "retrieval_mode": retrieval_mode,
        "fallback_reason": fallback_reason,
        "matched_chunks": [
            {
                "chunk_key": c["chunk_key"],
                "category": c["category"],
                "menu_section": c["menu_section"],
                "item_count": c["item_count"],
                "similarity": round(float(c.get("similarity") or 0.0), 4),
            }
            for c in matched_chunks
        ],
        "items": scored[:limit],
        "total_candidates": len(scored),
    }
