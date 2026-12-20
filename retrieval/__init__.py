"""Hybrid retrieval layer (category-chunk vector scan + BM25 + fallback)."""

from .bm25 import MenuBM25Index, get_bm25_index
from .embeddings import EMBEDDING_DIM, EmbeddingError, embed_batch, embed_text
from .hybrid import hybrid_search_menu

__all__ = [
    "EMBEDDING_DIM",
    "EmbeddingError",
    "MenuBM25Index",
    "embed_batch",
    "embed_text",
    "get_bm25_index",
    "hybrid_search_menu",
]
