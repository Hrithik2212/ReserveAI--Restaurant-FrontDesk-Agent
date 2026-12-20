"""Seed PostgreSQL + pgvector with the cleaned GoodFood Hearth dataset.

Usage:
    python scripts/seed_db.py            # idempotent upsert + embed missing vectors
    python scripts/seed_db.py --reset    # truncate all tables first, then seed
    python scripts/seed_db.py --reembed  # force recompute gemini-embedding-001 vectors
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pgvector import Vector

from db import get_conn, init_schema
from retrieval.embeddings import EMBEDDING_MODEL, EmbeddingError, embed_batch

DATA_DIR = ROOT / "data" / "goodfood_hearth"


def _load(name: str) -> dict[str, Any]:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _truncate_all(conn) -> None:
    tables = [
        "ab_trajectories", "attribution_events", "guardrail_logs", "staff_notes",
        "support_tickets", "offers", "feedback", "scheduled_events",
        "receipt_items", "receipts", "reservation_tables", "reservations",
        "message_reactions", "messages", "conversations", "memories", "peer_cards",
        "users", "promotions", "menu_items", "menu_chunks", "venue_tables", "venues",
    ]
    with conn.cursor() as cur:
        cur.execute(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE;")


def seed_catalog(conn) -> tuple[dict[str, str], dict[str, str]]:
    venues_doc = _load("venues.json")
    chunks_doc = _load("menu_chunks.json")
    items_doc = _load("menu_items.json")
    promos_doc = _load("promotions.json")

    venue_ids: dict[str, str] = {}
    with conn.cursor() as cur:
        for v in venues_doc["venues"]:
            cur.execute(
                """
                INSERT INTO venues (
                    venue_code, slug, name, city, area, address, pincode, phone, format,
                    open_hours, avg_cost_for_two_inr, rating, outdoor, parking,
                    wheelchair_accessible, unlimited_pizza, programs, tags, capacity,
                    max_single_table, zones, google_place_id, is_virtual,
                    source_template_slug, notes
                ) VALUES (
                    %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s::jsonb,%s,%s,%s,%s
                )
                ON CONFLICT (slug) DO UPDATE SET
                    venue_code = EXCLUDED.venue_code,
                    name = EXCLUDED.name,
                    city = EXCLUDED.city,
                    area = EXCLUDED.area,
                    address = EXCLUDED.address,
                    pincode = EXCLUDED.pincode,
                    phone = EXCLUDED.phone,
                    format = EXCLUDED.format,
                    open_hours = EXCLUDED.open_hours,
                    avg_cost_for_two_inr = EXCLUDED.avg_cost_for_two_inr,
                    rating = EXCLUDED.rating,
                    outdoor = EXCLUDED.outdoor,
                    parking = EXCLUDED.parking,
                    wheelchair_accessible = EXCLUDED.wheelchair_accessible,
                    unlimited_pizza = EXCLUDED.unlimited_pizza,
                    programs = EXCLUDED.programs,
                    tags = EXCLUDED.tags,
                    capacity = EXCLUDED.capacity,
                    max_single_table = EXCLUDED.max_single_table,
                    zones = EXCLUDED.zones,
                    google_place_id = EXCLUDED.google_place_id,
                    is_virtual = EXCLUDED.is_virtual,
                    source_template_slug = EXCLUDED.source_template_slug,
                    notes = EXCLUDED.notes
                RETURNING id::text AS id
                """,
                (
                    v["venue_code"], v["slug"], v["name"], v["city"], v["area"], v["address"],
                    v.get("pincode"), v.get("phone"), v["format"], v["open_hours"],
                    v["avg_cost_for_two_inr"], v["rating"], v["outdoor"], v["parking"],
                    v["wheelchair_accessible"], v["unlimited_pizza"],
                    json.dumps(v["programs"]), json.dumps(v["tags"]),
                    v["capacity"], v["max_single_table"], json.dumps(v["zones"]),
                    v["google_place_id"], v["is_virtual"], v.get("source_template_slug"), v.get("notes"),
                ),
            )
            vid = cur.fetchone()["id"]
            venue_ids[v["slug"]] = vid

            for t in v["tables"]:
                cur.execute(
                    """
                    INSERT INTO venue_tables (venue_id, table_code, seats, zone, combinable)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (venue_id, table_code) DO UPDATE SET
                        seats = EXCLUDED.seats,
                        zone = EXCLUDED.zone,
                        combinable = EXCLUDED.combinable
                    """,
                    (vid, t["table_id"], t["seats"], t["zone"], bool(t["combinable"])),
                )

        chunk_ids: dict[str, str] = {}
        for ch in chunks_doc["chunks"]:
            cur.execute(
                """
                INSERT INTO menu_chunks (
                    chunk_key, category, menu_section, title, chunk_text, item_ids, item_count
                ) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (chunk_key) DO UPDATE SET
                    category = EXCLUDED.category,
                    menu_section = EXCLUDED.menu_section,
                    title = EXCLUDED.title,
                    chunk_text = EXCLUDED.chunk_text,
                    item_ids = EXCLUDED.item_ids,
                    item_count = EXCLUDED.item_count,
                    updated_at = NOW()
                RETURNING id::text AS id
                """,
                (
                    ch["chunk_key"], ch["category"], ch["menu_section"], ch["title"],
                    ch["chunk_text"], json.dumps(ch["item_ids"]), ch["item_count"],
                ),
            )
            chunk_ids[ch["chunk_key"]] = cur.fetchone()["id"]

        item_ids: dict[str, str] = {}
        for it in items_doc["items"]:
            cur.execute(
                """
                INSERT INTO menu_items (
                    item_code, chunk_id, name, category, subcategory, menu_section,
                    full_description, prep_and_kitchen_notes, price_inr, prices,
                    dietary, metadata_allergens, tags, recommended_add_on, nutrition,
                    outlets_scope, tax_note, image_url, category_image_url, is_new_launch
                ) VALUES (
                    %s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s::jsonb,%s::jsonb,%s,%s::jsonb,%s::jsonb,%s,%s,%s,%s
                )
                ON CONFLICT (item_code) DO UPDATE SET
                    chunk_id = EXCLUDED.chunk_id,
                    name = EXCLUDED.name,
                    category = EXCLUDED.category,
                    subcategory = EXCLUDED.subcategory,
                    menu_section = EXCLUDED.menu_section,
                    full_description = EXCLUDED.full_description,
                    prep_and_kitchen_notes = EXCLUDED.prep_and_kitchen_notes,
                    price_inr = EXCLUDED.price_inr,
                    prices = EXCLUDED.prices,
                    dietary = EXCLUDED.dietary,
                    metadata_allergens = EXCLUDED.metadata_allergens,
                    tags = EXCLUDED.tags,
                    recommended_add_on = EXCLUDED.recommended_add_on,
                    nutrition = EXCLUDED.nutrition,
                    outlets_scope = EXCLUDED.outlets_scope,
                    tax_note = EXCLUDED.tax_note,
                    image_url = EXCLUDED.image_url,
                    category_image_url = EXCLUDED.category_image_url,
                    is_new_launch = EXCLUDED.is_new_launch,
                    updated_at = NOW()
                RETURNING id::text AS id
                """,
                (
                    it["item_code"], chunk_ids[it["chunk_key"]], it["name"], it["category"],
                    it.get("subcategory"), it["menu_section"], it["full_description"],
                    it["prep_and_kitchen_notes"], it.get("price_inr"),
                    json.dumps(it["prices"]) if it.get("prices") is not None else None,
                    it["dietary"], json.dumps(it["metadata_allergens"]), json.dumps(it["tags"]),
                    it.get("recommended_add_on"),
                    json.dumps(it["nutrition"]) if it.get("nutrition") is not None else None,
                    json.dumps(it["outlets_scope"]), it["tax_note"],
                    it.get("image_url"), it.get("category_image_url"), bool(it["is_new_launch"]),
                ),
            )
            item_ids[it["item_code"]] = cur.fetchone()["id"]

        for pr in promos_doc["promotions"]:
            cur.execute(
                """
                INSERT INTO promotions (
                    promo_code, kind, title, tagline, price_inr, price_note,
                    schedule, terms, details, eligible_outlet_slugs
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb)
                ON CONFLICT (promo_code) DO UPDATE SET
                    kind = EXCLUDED.kind,
                    title = EXCLUDED.title,
                    tagline = EXCLUDED.tagline,
                    price_inr = EXCLUDED.price_inr,
                    price_note = EXCLUDED.price_note,
                    schedule = EXCLUDED.schedule,
                    terms = EXCLUDED.terms,
                    details = EXCLUDED.details,
                    eligible_outlet_slugs = EXCLUDED.eligible_outlet_slugs
                """,
                (
                    pr["promo_code"], pr["kind"], pr["title"], pr.get("tagline"),
                    pr.get("price_inr"), pr.get("price_note"), pr.get("schedule"),
                    json.dumps(pr.get("terms", [])), json.dumps(pr.get("details", {})),
                    json.dumps(pr.get("eligible_outlet_slugs", "all")),
                ),
            )

    return venue_ids, item_ids


def seed_scenarios(conn, venue_ids: dict[str, str], item_ids: dict[str, str]) -> None:
    sc = _load("seed_scenarios.json")
    user_ids: dict[str, str] = {}
    booking_ids: dict[str, str] = {}
    receipt_ids: dict[str, str] = {}

    with conn.cursor() as cur:
        for u in sc["users"]:
            cur.execute(
                """
                INSERT INTO users (phone_or_handle, channel, name, embers_points, promo_opt_in, preferred_language)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (phone_or_handle) DO UPDATE SET
                    channel = EXCLUDED.channel,
                    name = EXCLUDED.name,
                    embers_points = EXCLUDED.embers_points,
                    promo_opt_in = EXCLUDED.promo_opt_in,
                    preferred_language = EXCLUDED.preferred_language
                RETURNING id::text AS id
                """,
                (u["phone_or_handle"], u["channel"], u["name"], u["embers_points"], u["promo_opt_in"], u["preferred_language"]),
            )
            uid = cur.fetchone()["id"]
            user_ids[u["phone_or_handle"]] = uid
            pc = u["peer_card"]
            cur.execute(
                """
                INSERT INTO peer_cards (
                    user_id, home_city, preferred_areas, dietary_summary, companions_diet,
                    favorite_dishes, emoji_affinity, rolling_summary
                ) VALUES (%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s::jsonb,%s,%s)
                ON CONFLICT (user_id) DO UPDATE SET
                    home_city = EXCLUDED.home_city,
                    preferred_areas = EXCLUDED.preferred_areas,
                    dietary_summary = EXCLUDED.dietary_summary,
                    companions_diet = EXCLUDED.companions_diet,
                    favorite_dishes = EXCLUDED.favorite_dishes,
                    emoji_affinity = EXCLUDED.emoji_affinity,
                    rolling_summary = EXCLUDED.rolling_summary,
                    updated_at = NOW()
                """,
                (
                    uid, pc["home_city"], json.dumps(pc["preferred_areas"]),
                    json.dumps(pc["dietary_summary"]), json.dumps(pc["companions_diet"]),
                    json.dumps(pc["favorite_dishes"]), pc["emoji_affinity"], pc["rolling_summary"],
                ),
            )

        # Avoid duplicate memories on repeated idempotent seeds.
        for mem in sc["memories"]:
            uid = user_ids[mem["user_phone"]]
            cur.execute(
                "SELECT id FROM memories WHERE user_id = %s AND subject = %s AND content = %s",
                (uid, mem["subject"], mem["content"]),
            )
            if cur.fetchone() is None:
                cur.execute(
                    """
                    INSERT INTO memories (user_id, subject, category, content, confidence, status)
                    VALUES (%s, %s, %s, %s, %s, 'active')
                    """,
                    (uid, mem["subject"], mem["category"], mem["content"], mem["confidence"]),
                )

        for r in sc["reservations"]:
            uid = user_ids[r["user_phone"]]
            vid = venue_ids[r["venue_slug"]]
            cur.execute(
                """
                INSERT INTO reservations (
                    booking_code, user_id, venue_id, guest_name, guest_phone,
                    booking_date, slot, party_size, status, dietary_note, occasion_note
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (booking_code) DO UPDATE SET
                    status = EXCLUDED.status,
                    booking_date = EXCLUDED.booking_date,
                    slot = EXCLUDED.slot,
                    party_size = EXCLUDED.party_size,
                    dietary_note = EXCLUDED.dietary_note,
                    occasion_note = EXCLUDED.occasion_note,
                    updated_at = NOW()
                RETURNING id::text AS id
                """,
                (
                    r["booking_code"], uid, vid, r["guest_name"], r["user_phone"],
                    r["booking_date"], r["slot"], r["party_size"], r["status"],
                    r.get("dietary_note"), r.get("occasion_note"),
                ),
            )
            rid = cur.fetchone()["id"]
            booking_ids[r["booking_code"]] = rid

            # Assign a deterministic matching table row if not already linked.
            cur.execute("SELECT 1 FROM reservation_tables WHERE reservation_id = %s LIMIT 1", (rid,))
            if cur.fetchone() is None:
                cur.execute(
                    """
                    SELECT id::text AS id FROM venue_tables
                    WHERE venue_id = %s AND seats >= %s
                    ORDER BY (zone = %s) DESC, seats ASC, table_code ASC
                    LIMIT 1
                    """,
                    (vid, r["party_size"], r.get("preferred_zone", "indoor")),
                )
                tbl = cur.fetchone()
                if tbl:
                    cur.execute(
                        """
                        INSERT INTO reservation_tables (reservation_id, table_id, booking_date, slot, active)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (rid, tbl["id"], r["booking_date"], r["slot"], r["status"] in ("HELD", "CONFIRMED", "MODIFIED")),
                    )

        for rc in sc["receipts"]:
            cur.execute(
                """
                INSERT INTO receipts (receipt_code, reservation_id, user_id, venue_id, total_inr, embers_earned, paid_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (receipt_code) DO UPDATE SET
                    total_inr = EXCLUDED.total_inr,
                    embers_earned = EXCLUDED.embers_earned
                RETURNING id::text AS id
                """,
                (
                    rc["receipt_code"], booking_ids.get(rc["booking_code"]),
                    user_ids[rc["user_phone"]], venue_ids[rc["venue_slug"]],
                    rc["total_inr"], rc["embers_earned"], rc["paid_at"],
                ),
            )
            rc_id = cur.fetchone()["id"]
            receipt_ids[rc["receipt_code"]] = rc_id
            cur.execute("DELETE FROM receipt_items WHERE receipt_id = %s", (rc_id,))
            for li in rc["items"]:
                cur.execute(
                    """
                    INSERT INTO receipt_items (receipt_id, menu_item_id, qty, unit_price_inr)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (rc_id, item_ids[li["item_code"]], li["qty"], li["unit_price_inr"]),
                )

        for conv in sc["conversations"]:
            uid = user_ids[conv["user_phone"]]
            cur.execute(
                """
                INSERT INTO conversations (user_id, thread_key, title, subtitle, scenario_key, mode, badge, unread_count)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (thread_key) DO UPDATE SET
                    title = EXCLUDED.title,
                    subtitle = EXCLUDED.subtitle,
                    mode = EXCLUDED.mode,
                    badge = EXCLUDED.badge,
                    unread_count = EXCLUDED.unread_count
                RETURNING id::text AS id
                """,
                (
                    uid, conv["thread_key"], conv["title"], conv["subtitle"],
                    conv["scenario_key"], conv["mode"], conv.get("badge"), conv.get("unread_count", 0),
                ),
            )
            cid = cur.fetchone()["id"]
            cur.execute("SELECT COUNT(*) AS cnt FROM messages WHERE conversation_id = %s", (cid,))
            if cur.fetchone()["cnt"] == 0:
                for msg in conv["messages"]:
                    cur.execute(
                        """
                        INSERT INTO messages (conversation_id, sender, mode, text, receipt_status, tapback, sentiment)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)
                        """,
                        (
                            cid, msg["sender"], msg["mode"], msg.get("text"),
                            msg.get("receipt_status"), msg.get("tapback"), msg.get("sentiment"),
                        ),
                    )

        for off in sc["offers"]:
            cur.execute(
                """
                INSERT INTO offers (user_id, code, tag, title, perk_desc, discount_meta, expires_at)
                VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s)
                ON CONFLICT (code) DO UPDATE SET
                    title = EXCLUDED.title,
                    perk_desc = EXCLUDED.perk_desc,
                    expires_at = EXCLUDED.expires_at
                """,
                (
                    user_ids[off["user_phone"]], off["code"], off["tag"], off["title"],
                    off["perk_desc"], json.dumps(off.get("discount_meta", {})), off["expires_at"],
                ),
            )

        for tk in sc["support_tickets"]:
            cur.execute(
                """
                INSERT INTO support_tickets (
                    ticket_code, user_id, venue_id, reservation_id, category, severity,
                    status, sla_minutes, preferred_followup, summary, assigned_to
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (ticket_code) DO UPDATE SET
                    status = EXCLUDED.status,
                    summary = EXCLUDED.summary,
                    assigned_to = EXCLUDED.assigned_to
                """,
                (
                    tk["ticket_code"], user_ids[tk["user_phone"]], venue_ids[tk["venue_slug"]],
                    booking_ids.get(tk.get("booking_code")), tk["category"], tk["severity"],
                    tk["status"], tk["sla_minutes"], tk.get("preferred_followup"),
                    tk["summary"], tk["assigned_to"],
                ),
            )

        for fb in sc["feedback"]:
            uid = user_ids[fb["user_phone"]]
            rid = booking_ids.get(fb.get("booking_code"))
            cur.execute("SELECT 1 FROM feedback WHERE user_id = %s AND reservation_id IS NOT DISTINCT FROM %s LIMIT 1", (uid, rid))
            if cur.fetchone() is None:
                cur.execute(
                    """
                    INSERT INTO feedback (
                        user_id, reservation_id, receipt_id, venue_id, rating,
                        sentiment, comment, review_link_clicked, draft_snippet
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        uid, rid, receipt_ids.get(fb.get("receipt_code")), venue_ids[fb["venue_slug"]],
                        fb["rating"], fb["sentiment"], fb["comment"], fb["review_link_clicked"], fb.get("draft_snippet"),
                    ),
                )

        cur.execute("SELECT COUNT(*) AS cnt FROM attribution_events")
        if cur.fetchone()["cnt"] == 0:
            for ev in sc["attribution_events"]:
                cur.execute(
                    """
                    INSERT INTO attribution_events (user_id, reservation_id, source_trigger, stage, revenue_inr)
                    VALUES (%s,%s,%s,%s,%s)
                    """,
                    (user_ids[ev["user_phone"]], booking_ids.get(ev.get("booking_code")), ev["source_trigger"], ev["stage"], ev["revenue_inr"]),
                )


def embed_rows(conn, *, reembed: bool = False) -> None:
    with conn.cursor() as cur:
        where = "" if reembed else "WHERE embedding IS NULL"
        cur.execute(f"SELECT id::text AS id, chunk_key, chunk_text FROM menu_chunks {where} ORDER BY chunk_key")
        chunks = cur.fetchall()

        if chunks:
            print(f"Embedding {len(chunks)} menu_chunks with {EMBEDDING_MODEL} (768-dim)...")
            try:
                vectors = embed_batch([c["chunk_text"] for c in chunks], task_type="RETRIEVAL_DOCUMENT")
                for ch, vec in zip(chunks, vectors):
                    cur.execute(
                        "UPDATE menu_chunks SET embedding = %s, embedding_model = %s, updated_at = NOW() WHERE id = %s",
                        (Vector(vec), EMBEDDING_MODEL, ch["id"]),
                    )
                print(f"  Embedded {len(chunks)} menu_chunks.")
            except EmbeddingError as exc:
                print(f"  WARNING: Skipping chunk embeddings ({exc}). BM25 fallback remains active.")
        else:
            print("All menu_chunks already embedded (use --reembed to refresh).")

        cur.execute(f"SELECT id::text AS id, content FROM memories {where} ORDER BY created_at")
        mems = cur.fetchall()
        if mems:
            print(f"Embedding {len(mems)} memories with {EMBEDDING_MODEL} (768-dim)...")
            try:
                vectors = embed_batch([m["content"] for m in mems], task_type="RETRIEVAL_DOCUMENT")
                for m, vec in zip(mems, vectors):
                    cur.execute(
                        "UPDATE memories SET embedding = %s, embedding_model = %s WHERE id = %s",
                        (Vector(vec), EMBEDDING_MODEL, m["id"]),
                    )
                print(f"  Embedded {len(mems)} memories.")
            except EmbeddingError as exc:
                print(f"  WARNING: Skipping memory embeddings ({exc}).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed GoodFood Hearth pgvector DB")
    parser.add_argument("--reset", action="store_true", help="Truncate all tables before seeding")
    parser.add_argument("--reembed", action="store_true", help="Force recomputing all vector embeddings")
    args = parser.parse_args()

    init_schema()
    with get_conn() as conn:
        if args.reset:
            print("Resetting all tables...")
            _truncate_all(conn)
        venue_ids, item_ids = seed_catalog(conn)
        seed_scenarios(conn, venue_ids, item_ids)
        embed_rows(conn, reembed=args.reembed)
        with conn.cursor() as cur:
            for tbl in ("venues", "venue_tables", "menu_chunks", "menu_items", "promotions", "users", "memories", "reservations", "receipts", "conversations", "messages", "offers", "support_tickets", "feedback"):
                cur.execute(f"SELECT COUNT(*) AS c FROM {tbl}")
                print(f"  {tbl:20s}: {cur.fetchone()['c']}")


if __name__ == "__main__":
    main()
