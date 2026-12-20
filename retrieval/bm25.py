"""In-process BM25 lexical index backed by PostgreSQL menu_items."""

from __future__ import annotations

import re
import threading
from typing import Any

from rank_bm25 import BM25Okapi

from db import get_conn

TOKEN_RE = re.compile(r"[a-z0-9]+")

# Lightweight domain query expansion for food/drink phrasing.
QUERY_SYNONYMS: dict[str, list[str]] = {
    "spicy": ["chilli", "jalapeno", "hot", "diavola", "peri"],
    "hot": ["spicy", "chilli", "jalapeno"],
    "dairyfree": ["vegan", "cashew", "plant"],
    "nondairy": ["vegan", "cashew", "plant"],
    "lactose": ["vegan", "dairy"],
    "sweet": ["dessert", "tiramisu", "cheesecake", "sundae", "shake", "chocolate"],
    "dessert": ["tiramisu", "cheesecake", "sundae", "beignet", "sweet"],
    "booze": ["wine", "mead", "cocktail", "sangria"],
    "alcohol": ["wine", "mead", "cocktail", "sangria"],
    "drinks": ["beverage", "coffee", "brew", "kombucha", "shake", "wine"],
    "morning": ["breakfast", "toastie", "bagel", "beignet", "coffee"],
    "brunch": ["breakfast", "toastie", "bagel", "sandwich"],
    "pie": ["pizza", "sourdough", "calzone"],
    "cheese": ["mozzarella", "feta", "parmesan", "cheddar", "burrata", "ricotta", "stracciatello"],
    "nut": ["cashew", "almond", "walnut", "pesto", "hazelnut", "pistachio"],
    "nuts": ["cashew", "almond", "walnut", "pesto", "hazelnut", "pistachio"],
    "best": ["signature", "classic", "new"],
    "bestseller": ["signature", "classic"],
    "bestsellers": ["signature", "classic"],
    "seller": ["signature", "classic"],
    "sellers": ["signature", "classic"],
    "popular": ["signature", "classic"],
    "recommend": ["signature", "classic", "new"],
    "recommended": ["signature", "classic", "new"],
    "favorite": ["signature", "classic"],
    "favourite": ["signature", "classic"],
    "top": ["signature", "classic"],
}


def tokenize(text: str) -> list[str]:
    low = (text or "").lower().replace("dairy-free", "dairyfree").replace("non-dairy", "nondairy")
    return TOKEN_RE.findall(low)


def expand_query_tokens(query: str) -> tuple[list[str], list[str]]:
    base = tokenize(query)
    syns: list[str] = []
    for tok in base:
        for syn in QUERY_SYNONYMS.get(tok, []):
            if syn not in base and syn not in syns:
                syns.append(syn)
    return base, syns


def _item_doc_tokens(item: dict[str, Any]) -> list[str]:
    tags = " ".join(item.get("tags") or [])
    weighted = " ".join([
        item.get("name", ""),
        item.get("name", ""),
        item.get("name", ""),
        item.get("category", ""),
        item.get("category", ""),
        tags,
        tags,
        item.get("full_description", ""),
        item.get("prep_and_kitchen_notes", ""),
        item.get("dietary", ""),
    ])
    return tokenize(weighted)


class MenuBM25Index:
    """Thread-safe BM25Okapi index over all menu_items rows."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self._bm25: BM25Okapi | None = None

    def refresh(self) -> int:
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
                    ORDER BY m.item_code
                    """
                )
                rows = cur.fetchall()
        corpus = [_item_doc_tokens(r) for r in rows]
        with self._lock:
            self._items = rows
            self._bm25 = BM25Okapi(corpus) if corpus else None
        return len(rows)

    def ensure_loaded(self) -> None:
        if self._bm25 is None:
            self.refresh()

    def search(
        self,
        query: str,
        *,
        limit: int = 20,
        category: str | None = None,
        venue_slug: str | None = None,
        max_price: int | None = None,
        new_launch_only: bool = False,
    ) -> list[tuple[dict[str, Any], float]]:
        self.ensure_loaded()
        with self._lock:
            if not self._bm25 or not self._items:
                return []
            base_tokens, syn_tokens = expand_query_tokens(query)
            if base_tokens:
                base_scores = self._bm25.get_scores(base_tokens)
                syn_scores = self._bm25.get_scores(syn_tokens) if syn_tokens else [0.0] * len(self._items)
                # Literal user tokens dominate; synonyms gently boost related categories.
                scores = [float(b) + 0.2 * float(s) for b, s in zip(base_scores, syn_scores)]
            else:
                scores = [0.0] * len(self._items)
            items = list(self._items)

        results: list[tuple[dict[str, Any], float]] = []
        cat_filter = category.lower().strip() if category else None
        slug_filter = venue_slug.lower().strip() if venue_slug else None

        for item, score in zip(items, scores):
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
            if base_tokens and score <= 0.0 and not (cat_filter or new_launch_only):
                continue
            results.append((item, float(score)))

        results.sort(key=lambda pair: pair[1], reverse=True)
        return results[:limit]


_default_index = MenuBM25Index()


def get_bm25_index() -> MenuBM25Index:
    return _default_index
