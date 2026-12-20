"""1. DB Schema, pgvector Extension, Seed Integrity & No-HNSW Audit."""

from __future__ import annotations

from pathlib import Path

from db import get_conn

ROOT = Path(__file__).resolve().parent.parent


def test_pgvector_extension_enabled():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT extname, extversion FROM pg_extension WHERE extname = 'vector'")
            row = cur.fetchone()
    assert row is not None, "pgvector extension is not enabled"


def test_no_hnsw_index_on_small_tables():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT indexname, tablename, indexdef
                FROM pg_indexes
                WHERE tablename IN ('menu_chunks', 'memories')
                  AND indexdef ILIKE '%hnsw%'
                """
            )
            rows = cur.fetchall()
    assert rows == [], f"Unexpected HNSW index on small tables: {rows}"


def test_catalog_counts_and_cities():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT city, COUNT(*) AS cnt FROM venues GROUP BY city")
            by_city = {r["city"]: r["cnt"] for r in cur.fetchall()}
            assert sum(by_city.values()) == 62
            assert by_city["Bengaluru"] == 24
            assert by_city["Chennai"] == 19
            assert by_city["Hyderabad"] == 19

            cur.execute("SELECT COUNT(*) AS c FROM venue_tables")
            assert cur.fetchone()["c"] >= 900

            cur.execute("SELECT COUNT(*) AS c FROM menu_chunks")
            assert cur.fetchone()["c"] == 30

            cur.execute("SELECT COUNT(*) AS c FROM menu_items")
            assert cur.fetchone()["c"] == 197

            cur.execute("SELECT COUNT(*) AS c FROM promotions")
            assert cur.fetchone()["c"] >= 8

            cur.execute("SELECT COUNT(*) AS c FROM users")
            assert cur.fetchone()["c"] >= 6


def test_chunk_embeddings_are_768_dim_when_present():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS total,
                       COUNT(embedding) AS embedded,
                       MIN(vector_dims(embedding)) AS min_dim,
                       MAX(vector_dims(embedding)) AS max_dim
                FROM menu_chunks
                """
            )
            row = cur.fetchone()
    assert row["total"] == 30
    if row["embedded"] > 0:
        assert row["min_dim"] == 768 and row["max_dim"] == 768


def test_manual_menu_fixes_persisted():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT item_code, full_description, prep_and_kitchen_notes, metadata_allergens
                FROM menu_items
                WHERE item_code IN ('PIZ-003','PIZ-004','PIZ-012','APP-001','VGN-007','DIP-002','DEL-003')
                """
            )
            rows = {r["item_code"]: r for r in cur.fetchall()}

    assert "dairy" in rows["PIZ-003"]["metadata_allergens"]
    assert "parmesan" in rows["PIZ-003"]["prep_and_kitchen_notes"].lower()
    assert "dairy" in rows["APP-001"]["metadata_allergens"]
    assert "butter" in rows["APP-001"]["prep_and_kitchen_notes"].lower()
    assert "dairy" in rows["PIZ-004"]["metadata_allergens"]
    assert "egg" not in rows["PIZ-012"]["metadata_allergens"]  # eggplant != egg
    assert "nuts" in rows["VGN-007"]["metadata_allergens"]
    assert "dairy" not in rows["VGN-007"]["metadata_allergens"]
    assert "nuts" in rows["DIP-002"]["metadata_allergens"]
    assert "dairy" in rows["DIP-002"]["metadata_allergens"]
    assert "dairy" in rows["DEL-003"]["metadata_allergens"]


def test_all_dish_image_urls_exist_on_disk():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT item_code, image_url FROM menu_items WHERE image_url IS NOT NULL")
            rows = cur.fetchall()
    assert len(rows) >= 75
    missing = []
    for r in rows:
        rel = r["image_url"].lstrip("/")
        if not (ROOT / "frontend" / "public" / rel).exists():
            missing.append((r["item_code"], r["image_url"]))
    assert not missing, f"Broken dish image paths: {missing[:5]}"
