"""2. Hybrid Chunk-Vector + BM25 Search & Automatic BM25 Fallback Tests."""

from __future__ import annotations

from retrieval import EmbeddingError, hybrid_search_menu


def _failing_embed(*args, **kwargs):
    raise EmbeddingError("Simulated Gemini 429 quota error")


def test_bm25_fallback_on_embedding_error():
    res = hybrid_search_menu("spicy wood-fired pizza", limit=6, embed_fn=_failing_embed)
    assert res["retrieval_mode"] == "bm25_fallback"
    assert "Simulated Gemini 429" in (res["fallback_reason"] or "")
    assert len(res["items"]) > 0
    names = [i["name"].lower() for i in res["items"]]
    assert any("anna" in n or "diavola" in n or "pizza" in i["category"].lower() for i, n in zip(res["items"], names))


def test_hybrid_mode_uses_category_chunks_when_available():
    res = hybrid_search_menu("vegan cashew cheese pizza", limit=6)
    assert len(res["items"]) > 0
    if res["retrieval_mode"] == "hybrid":
        cats = [c["category"] for c in res["matched_chunks"]]
        assert "Vegan Pizzas" in cats
    else:
        # Allowed cleanly only if key/API offline during test run.
        assert res["fallback_reason"] is not None


def test_golden_queries_bm25_mode():
    queries = [
        ("garlic bread", lambda items: any("garlic bread" in i["name"].lower() for i in items)),
        ("cold brew matcha", lambda items: any("brew" in i["category"].lower() or "matcha" in i["name"].lower() for i in items)),
        ("tiramisu dessert", lambda items: any("tiramisu" in i["name"].lower() for i in items)),
        ("wine", lambda items: any(i["category"].startswith("Wine - ") for i in items)),
        ("best sellers", lambda items: any("signature" in (i.get("tags") or []) for i in items) and not all(i["category"].startswith("Deli - ") for i in items)),
    ]
    for q, check in queries:
        res = hybrid_search_menu(q, limit=6, force_bm25=True)
        assert res["retrieval_mode"] == "bm25_fallback"
        assert check(res["items"]), f"Query '{q}' returned {[i['name'] for i in res['items']]}"


def test_outlet_scoping_excludes_wine_outside_indiranagar():
    res_ind = hybrid_search_menu("wine", venue_slug="indiranagar", limit=5, force_bm25=True)
    res_cs = hybrid_search_menu("wine", venue_slug="church-street", limit=5, force_bm25=True)
    assert any(i["category"].startswith("Wine - ") for i in res_ind["items"])
    assert not any(i["category"].startswith("Wine - ") for i in res_cs["items"])
