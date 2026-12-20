"""Discovery MCP tools: restaurants, outlet details, hybrid menu search, offers/programs."""

from __future__ import annotations

from typing import Any

from db import get_conn
from retrieval import hybrid_search_menu
from .common import err_response, ok_response, resolve_venue, serialize_row


def search_restaurants(
    city: str | None = None,
    area: str | None = None,
    party_size: int | None = None,
    min_rating: float | None = None,
    max_cost: int | None = None,
    tag: str | None = None,
    program: str | None = None,
    outdoor: bool | None = None,
    parking: bool | None = None,
    wheelchair_accessible: bool | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []

    if city:
        clauses.append("LOWER(city) LIKE LOWER(%s)")
        params.append(f"%{city.strip()}%")
    if area:
        clauses.append("(LOWER(area) LIKE LOWER(%s) OR LOWER(name) LIKE LOWER(%s) OR LOWER(address) LIKE LOWER(%s))")
        pat = f"%{area.strip()}%"
        params.extend([pat, pat, pat])
    if party_size is not None:
        clauses.append("capacity >= %s")
        params.append(party_size)
    if min_rating is not None:
        clauses.append("rating >= %s")
        params.append(min_rating)
    if max_cost is not None:
        clauses.append("avg_cost_for_two_inr <= %s")
        params.append(max_cost)
    if tag:
        clauses.append("tags @> %s::jsonb")
        params.append(f'["{tag.strip().lower()}"]')
    if program:
        clauses.append("programs @> %s::jsonb")
        params.append(f'["{program.strip().lower()}"]')
    if outdoor is not None:
        clauses.append("outdoor = %s")
        params.append(outdoor)
    if parking is not None:
        clauses.append("parking = %s")
        params.append(parking)
    if wheelchair_accessible is not None:
        clauses.append("wheelchair_accessible = %s")
        params.append(wheelchair_accessible)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT id::text AS id, venue_code, slug, name, city, area, address, phone,
                       format, open_hours, avg_cost_for_two_inr, rating::float AS rating,
                       outdoor, parking, wheelchair_accessible, unlimited_pizza,
                       programs, tags, capacity, max_single_table, zones,
                       google_place_id, is_virtual
                FROM venues
                {where_sql}
                ORDER BY is_virtual ASC, rating DESC, avg_cost_for_two_inr ASC
                LIMIT %s
                """,
                [*params, max(1, min(limit, 25))],
            )
            rows = cur.fetchall()
            cur.execute(f"SELECT COUNT(*) AS total FROM venues {where_sql}", params)
            total = cur.fetchone()["total"]

    for r in rows:
        r["can_seat_single_table"] = (party_size <= r["max_single_table"]) if party_size else True

    note = f"Matched {total} GoodFood Hearth outlet(s)"
    if area:
        note += f" in/near {area}"
    if city:
        note += f" ({city})"
    return ok_response(
        {"venues": rows, "total_matched": total},
        thought_note=note + ".",
    )


def get_restaurant_details(venue_id_or_slug: str) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            venue = resolve_venue(cur, venue_id_or_slug)
            if not venue:
                return err_response(f"Unknown venue: {venue_id_or_slug}")
            cur.execute(
                """
                SELECT seats, zone, COUNT(*) AS count,
                       SUM(CASE WHEN combinable THEN 1 ELSE 0 END) AS combinable_count
                FROM venue_tables
                WHERE venue_id = %s
                GROUP BY seats, zone
                ORDER BY zone, seats
                """,
                (venue["id"],),
            )
            table_summary = cur.fetchall()

    data = serialize_row(venue)
    data["rating"] = float(data["rating"])
    data["table_summary"] = table_summary
    data["hold_policy"] = "5-minute hold before confirmation; 15-minute grace window after confirmed slot."
    return ok_response(
        data,
        thought_note=f"Loaded {data['name']} ({data['capacity']} seats, {data['open_hours']}, 15-min hold grace).",
    )


def search_menu_items(
    query: str,
    venue_id_or_slug: str | None = None,
    category: str | None = None,
    max_price: int | None = None,
    new_launch_only: bool = False,
    limit: int = 8,
    force_bm25: bool = False,
) -> dict[str, Any]:
    venue_slug: str | None = None
    if venue_id_or_slug:
        with get_conn() as conn:
            with conn.cursor() as cur:
                v = resolve_venue(cur, venue_id_or_slug)
                if not v:
                    return err_response(f"Unknown venue: {venue_id_or_slug}")
                venue_slug = v["slug"]

    result = hybrid_search_menu(
        query,
        limit=max(1, min(limit, 20)),
        category=category,
        venue_slug=venue_slug,
        max_price=max_price,
        new_launch_only=new_launch_only,
        force_bm25=force_bm25,
    )

    # Avoid repeating generic category fallback photos across multiple cards
    # or surfacing known mislabeled assets.
    blocked_fallbacks = {
        "/assets/brikoven/gallery/deli_02_img_1965.jpg",
        "/assets/brikoven/gallery/home_04_ram.png",
    }
    used_fallbacks: set[str] = set()
    carousel_items: list[dict[str, Any]] = []
    for it in result["items"][:6]:
        img_url = it.get("image_url") or ""
        if not img_url:
            cat_img = it.get("category_image_url") or ""
            if cat_img and cat_img not in blocked_fallbacks and cat_img not in used_fallbacks:
                img_url = cat_img
                used_fallbacks.add(cat_img)
        carousel_items.append(
            {
                "id": it["item_code"],
                "name": it["name"],
                "price": f"₹{it['price_inr']}" if it.get("price_inr") is not None else "Market",
                "badge": "NEW" if it.get("is_new_launch") else "STAFF CHECK",
                "image": img_url,
                "blurb": (it.get("full_description") or "")[:90],
            }
        )
    note = (
        f"Searched menu via {result['retrieval_mode']} "
        f"({len(result['items'])} items across {len(result['matched_chunks'])} chunks)."
    )
    if result.get("fallback_reason"):
        note += f" Fallback reason: {result['fallback_reason']}"
    return ok_response(
        result,
        thought_note=note,
        card_hint={"type": "dish_carousel", "heading": "Menu matches (awaiting safety check)", "items": carousel_items}
        if carousel_items
        else None,
    )


def get_offers_and_programs(
    venue_id_or_slug: str | None = None,
    promo_type: str | None = None,
) -> dict[str, Any]:
    venue_slug: str | None = None
    venue_name: str | None = None
    with get_conn() as conn:
        with conn.cursor() as cur:
            if venue_id_or_slug:
                v = resolve_venue(cur, venue_id_or_slug)
                if not v:
                    return err_response(f"Unknown venue: {venue_id_or_slug}")
                venue_slug = v["slug"]
                venue_name = v["name"]

            if promo_type:
                cur.execute(
                    "SELECT * FROM promotions WHERE active = TRUE AND kind = %s ORDER BY promo_code",
                    (promo_type.strip().lower(),),
                )
            else:
                cur.execute("SELECT * FROM promotions WHERE active = TRUE ORDER BY kind, promo_code")
            rows = cur.fetchall()

    matched: list[dict[str, Any]] = []
    for r in rows:
        scope = r.get("eligible_outlet_slugs", "all")
        eligible = True
        if venue_slug and isinstance(scope, list):
            eligible = venue_slug.lower() in [s.lower() for s in scope]
        row = serialize_row(r)
        row["eligible_for_requested_venue"] = eligible
        matched.append(row)

    card_hint = None
    if matched:
        first_offer = next((m for m in matched if m["kind"] == "offer" and m["eligible_for_requested_venue"]), None)
        if first_offer:
            card_hint = {
                "type": "offer_card",
                "tag": "GOODFOOD HEARTH OFFER",
                "title": first_offer["title"],
                "description": first_offer.get("price_note") or first_offer.get("tagline") or "",
                "validity": first_offer.get("schedule") or "See terms",
                "code": first_offer["promo_code"],
            }

    note = f"Loaded {len(matched)} offers/programs" + (f" for {venue_name}." if venue_name else ".")
    return ok_response({"promotions": matched, "venue_slug": venue_slug}, thought_note=note, card_hint=card_hint)
