"""Generate data/brikoven/outlets.json with all 14 real Bengaluru outlets
and deterministic realistic table & seat inventories (seed=2016)."""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]

UNLIMITED_PIZZA_SLUGS = {
    "sarjapur",
    "aecs",
    "vidyaranyapura",
    "bellandur",
    "palace-road",
    "whitefield",
}

RAW_OUTLETS: List[Dict] = [
    {
        "id": "BO-01",
        "slug": "church-street",
        "name": "Brik Oven — Church Street",
        "area": "Church Street",
        "address": "#19, Church St, Bangalore 560001",
        "pincode": "560001",
        "phone": "+91 9148100119",
        "address_source": "verified_brikoven_site",
        "format": "flagship",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1300,
        "rating": 4.5,
        "outdoor": False,
        "parking": False,
        "wheelchair_accessible": False,
        "programs": ["focaccia-lunch", "mini-pizzas", "deli", "pizza-workshop"],
        "tags": ["flagship", "est-2016", "date-night", "central", "groups"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 6), ("oven-counter", 2, 2), ("indoor", 6, 2)],
        "notes": "Original 2016 flagship outlet."
    },
    {
        "id": "BO-02",
        "slug": "indiranagar",
        "name": "Brik Oven — Indiranagar",
        "area": "Indiranagar",
        "address": "872/A, HAL 2nd Stage, 80 Ft Road, Bangalore 560038",
        "pincode": "560038",
        "phone": "+91 6364938519",
        "address_source": "verified_brikoven_site",
        "format": "flagship",
        "open_hours": "08:00-23:00",
        "avg_cost_for_two_inr": 1400,
        "rating": 4.6,
        "outdoor": True,
        "parking": False,
        "wheelchair_accessible": True,
        "programs": ["focaccia-lunch", "mini-pizzas", "breakfast", "wine", "deli", "pizza-workshop"],
        "tags": ["flagship", "wine", "breakfast", "outdoor", "date-night", "groups"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 7), ("outdoor", 4, 4), ("indoor", 6, 2), ("outdoor", 8, 1), ("oven-counter", 2, 2)],
        "notes": "Features curated wine menu and breakfast service."
    },
    {
        "id": "BO-03",
        "slug": "koramangala",
        "name": "Brik Oven — Koramangala",
        "area": "Koramangala",
        "address": "Prem Chambers, Jyoti Nivas College Rd, Koramangala Industrial Layout, Bengaluru 560034",
        "pincode": "560034",
        "phone": "080-40998032",
        "address_source": "verified_brikoven_site",
        "format": "flagship",
        "open_hours": "08:00-23:00",
        "avg_cost_for_two_inr": 1300,
        "rating": 4.5,
        "outdoor": True,
        "parking": False,
        "wheelchair_accessible": True,
        "programs": ["focaccia-lunch", "mini-pizzas", "breakfast", "deli", "pizza-workshop"],
        "tags": ["flagship", "outdoor", "groups", "students", "date-night"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 6), ("outdoor", 4, 3), ("indoor", 6, 2), ("oven-counter", 2, 2)],
        "notes": ""
    },
    {
        "id": "BO-04",
        "slug": "whitefield",
        "name": "Brik Oven — Whitefield",
        "area": "Whitefield",
        "address": "20-A3, Ground Floor, Santosh Tower, 3rd Road, EPIP Zone, Whitefield, Bengaluru 560066",
        "pincode": "560066",
        "phone": "080-48145609",
        "address_source": "verified_brikoven_site",
        "format": "tech-park",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1300,
        "rating": 4.4,
        "outdoor": False,
        "parking": True,
        "wheelchair_accessible": True,
        "programs": ["unlimited-pizza", "focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["unlimited-pizza", "corporate", "groups", "parking", "family"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 7), ("indoor", 6, 3), ("indoor", 8, 1), ("oven-counter", 2, 2)],
        "notes": "Unlimited Pizza Tue-Thu 12-6 PM (Rs 699 + 5% GST)."
    },
    {
        "id": "BO-05",
        "slug": "hsr",
        "name": "Brik Oven — HSR Layout",
        "area": "HSR Layout",
        "address": "1791, 19th Main Rd, Vanganahalli, 1st Sector, HSR Layout, Bengaluru 560102",
        "pincode": "560102",
        "phone": "+91 9972307487",
        "address_source": "verified_brikoven_site",
        "format": "neighborhood",
        "open_hours": "08:00-23:00",
        "avg_cost_for_two_inr": 1250,
        "rating": 4.5,
        "outdoor": True,
        "parking": False,
        "wheelchair_accessible": True,
        "programs": ["focaccia-lunch", "mini-pizzas", "breakfast", "deli"],
        "tags": ["family", "groups", "outdoor", "neighborhood", "work-friendly"],
        "table_plan": [("indoor", 2, 3), ("indoor", 4, 6), ("outdoor", 4, 3), ("indoor", 6, 2)],
        "notes": ""
    },
    {
        "id": "BO-06",
        "slug": "bellandur",
        "name": "Brik Oven — Bellandur (RMZ Ecoworld)",
        "area": "Bellandur",
        "address": "Shop No. 17, First Floor, RMZ Ecoworld 30, Bhoganahalli Village, Varthur Hobli, Bellandur, Bengaluru 560103",
        "pincode": "560103",
        "phone": "+91 7760295454",
        "address_source": "verified_brikoven_site",
        "format": "tech-park",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1300,
        "rating": 4.4,
        "outdoor": True,
        "parking": True,
        "wheelchair_accessible": True,
        "programs": ["unlimited-pizza", "focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["unlimited-pizza", "corporate", "tech-park", "parking", "groups"],
        "table_plan": [("indoor", 2, 3), ("indoor", 4, 6), ("outdoor", 4, 3), ("indoor", 6, 2), ("indoor", 8, 1)],
        "notes": "Unlimited Pizza Tue-Thu 12-6 PM (Rs 699 + 5% GST)."
    },
    {
        "id": "BO-07",
        "slug": "palace-road",
        "name": "Brik Oven — Palace Road",
        "area": "Palace Road",
        "address": "Prestige Trade Towers, Palace Rd, High Grounds, Sampangi Rama Nagar, Bengaluru 560001",
        "pincode": "560001",
        "phone": "+91 8884700088",
        "address_source": "verified_brikoven_site",
        "format": "flagship",
        "open_hours": "08:00-23:00",
        "avg_cost_for_two_inr": 1400,
        "rating": 4.6,
        "outdoor": True,
        "parking": True,
        "wheelchair_accessible": True,
        "programs": ["unlimited-pizza", "focaccia-lunch", "mini-pizzas", "breakfast", "deli", "pizza-workshop"],
        "tags": ["unlimited-pizza", "breakfast", "outdoor", "corporate", "parking", "date-night"],
        "table_plan": [("indoor", 2, 3), ("indoor", 4, 7), ("outdoor", 4, 4), ("indoor", 6, 2), ("outdoor", 8, 1)],
        "notes": "Al-fresco breakfast-ready space; Unlimited Pizza Tue-Thu 12-6 PM."
    },
    {
        "id": "BO-08",
        "slug": "sarjapur",
        "name": "Brik Oven — Sarjapur",
        "area": "Sarjapur",
        "address": "Street 1522, Carmelaram Rd, Hadosiddapura, Chikkakannalli, Bengaluru 560035",
        "pincode": "560035",
        "phone": "+91 9741323435",
        "address_source": "verified_brikoven_site",
        "format": "flagship",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1300,
        "rating": 4.5,
        "outdoor": True,
        "parking": True,
        "wheelchair_accessible": True,
        "programs": ["unlimited-pizza", "focaccia-lunch", "mini-pizzas", "deli", "pizza-workshop"],
        "tags": ["unlimited-pizza", "family", "groups", "outdoor", "parking"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 7), ("outdoor", 4, 4), ("indoor", 6, 2), ("outdoor", 8, 1)],
        "notes": "Featured Unlimited Pizza outlet on brikoven.com (Tue-Thu 12-6 PM)."
    },
    {
        "id": "BO-09",
        "slug": "manyata",
        "name": "Brik Oven — Manyata Business Park",
        "area": "Manyata",
        "address": "Shop No. 25, Ground Floor, Embassy Manyata Business Park, Nagawara, Outer Ring Road, Bangalore 560045",
        "pincode": "560045",
        "phone": "+91 6364938518",
        "address_source": "verified_brikoven_site",
        "format": "tech-park",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1250,
        "rating": 4.4,
        "outdoor": False,
        "parking": True,
        "wheelchair_accessible": True,
        "programs": ["focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["corporate", "tech-park", "parking", "groups", "lunch"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 7), ("indoor", 6, 2), ("oven-counter", 2, 1)],
        "notes": ""
    },
    {
        "id": "BO-10",
        "slug": "kanakapura",
        "name": "Brik Oven — Kanakapura Road (Forum Falcon City)",
        "area": "Kanakapura Road",
        "address": "Unit No. 3F-307, 3rd Floor, Forum Falcon City, Kanakapura Rd, Konanakunte Cross Metro Station, Bengaluru 560062",
        "pincode": "560062",
        "phone": "+91 6364924325",
        "address_source": "verified_brikoven_site",
        "format": "mall",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1250,
        "rating": 4.4,
        "outdoor": False,
        "parking": True,
        "wheelchair_accessible": True,
        "programs": ["focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["mall", "family", "parking", "metro-adjacent", "groups"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 7), ("indoor", 6, 3)],
        "notes": "Inside Forum Falcon City mall."
    },
    {
        "id": "BO-11",
        "slug": "jp-nagar",
        "name": "Brik Oven — JP Nagar",
        "area": "JP Nagar",
        "address": "15th Cross Rd, JP Nagar, Bengaluru 560078",
        "pincode": "560078",
        "phone": None,
        "address_source": "verified_public_listing",
        "format": "neighborhood",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1250,
        "rating": 4.5,
        "outdoor": False,
        "parking": False,
        "wheelchair_accessible": True,
        "programs": ["focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["neighborhood", "family", "groups", "south-bengaluru"],
        "table_plan": [("indoor", 2, 3), ("indoor", 4, 6), ("indoor", 6, 2), ("oven-counter", 2, 2)],
        "notes": "Listed on /reservation outlet selector; exact street number verified at locality level."
    },
    {
        "id": "BO-12",
        "slug": "aecs",
        "name": "Brik Oven — AECS Layout",
        "area": "AECS Layout",
        "address": "No. 299, 60 Feet Road, Block A, AECS Layout, Brookefield, Bengaluru 560037",
        "pincode": "560037",
        "phone": None,
        "address_source": "verified_public_listing",
        "format": "neighborhood",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1200,
        "rating": 4.4,
        "outdoor": False,
        "parking": False,
        "wheelchair_accessible": True,
        "programs": ["unlimited-pizza", "focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["unlimited-pizza", "neighborhood", "family", "east-bengaluru"],
        "table_plan": [("indoor", 2, 4), ("indoor", 4, 6), ("indoor", 6, 2)],
        "notes": "Unlimited Pizza Tue-Thu 12-6 PM (Rs 699 + 5% GST)."
    },
    {
        "id": "BO-13",
        "slug": "vidyaranyapura",
        "name": "Brik Oven — Vidyaranyapura",
        "area": "Vidyaranyapura",
        "address": "Ground Floor, 1238, BEL Layout 1st Block, HMT Layout, Vidyaranyapura, Bengaluru 560097",
        "pincode": "560097",
        "phone": None,
        "address_source": "verified_public_listing",
        "format": "neighborhood",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1200,
        "rating": 4.4,
        "outdoor": False,
        "parking": True,
        "wheelchair_accessible": True,
        "programs": ["unlimited-pizza", "focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["unlimited-pizza", "neighborhood", "family", "north-bengaluru"],
        "table_plan": [("indoor", 2, 3), ("indoor", 4, 6), ("indoor", 6, 2)],
        "notes": "Unlimited Pizza Tue-Thu 12-6 PM (Rs 699 + 5% GST)."
    },
    {
        "id": "BO-14",
        "slug": "akshay-nagar",
        "name": "Brik Oven — Akshay Nagar",
        "area": "Akshay Nagar",
        "address": "Akshay Nagar, Begur Road area, Bengaluru 560068",
        "pincode": "560068",
        "phone": None,
        "address_source": "verified_public_listing",
        "format": "compact",
        "open_hours": "11:00-23:00",
        "avg_cost_for_two_inr": 1200,
        "rating": 4.3,
        "outdoor": False,
        "parking": False,
        "wheelchair_accessible": False,
        "programs": ["focaccia-lunch", "mini-pizzas", "deli"],
        "tags": ["compact", "neighborhood", "south-bengaluru"],
        "table_plan": [("indoor", 2, 3), ("indoor", 4, 5), ("indoor", 6, 1)],
        "notes": "Listed on /reservation outlet selector; exact street number not published on brikoven.com."
    },
]


def build_tables(table_plan: List[tuple], rng: random.Random) -> List[Dict]:
    tables: List[Dict] = []
    idx = 1
    for zone, seats, count in table_plan:
        for _ in range(count):
            tables.append(
                {
                    "table_id": f"T{idx:02d}",
                    "seats": seats,
                    "zone": zone,
                    "combinable": zone in ("indoor", "outdoor") and seats in (2, 4) and rng.random() < 0.85,
                }
            )
            idx += 1
    return tables


def main() -> None:
    rng = random.Random(2016)
    outlets = []
    for raw in RAW_OUTLETS:
        raw_copy = dict(raw)
        plan = raw_copy.pop("table_plan")
        tables = build_tables(plan, rng)
        table_summary: Dict[str, int] = {}
        for t in tables:
            key = f"{t['seats']}_top"
            table_summary[key] = table_summary.get(key, 0) + 1
        zones = sorted({t["zone"] for t in tables})
        total_seats = sum(t["seats"] for t in tables)
        outlet = {
            **raw_copy,
            "unlimited_pizza": raw_copy["slug"] in UNLIMITED_PIZZA_SLUGS,
            "total_tables": len(tables),
            "total_seats": total_seats,
            "capacity": total_seats,
            "max_single_table": max(t["seats"] for t in tables),
            "table_summary": table_summary,
            "zones": zones,
            "tables": tables,
            "data_provenance": {
                "name_slug_area": "verified_brikoven_site",
                "unlimited_pizza_and_programs": "verified_brikoven_site",
                "address_phone": raw_copy["address_source"],
                "open_hours_cost_rating_amenities": "estimated_from_public_listings",
                "tables_and_seats": "generated_realistic_seed_2016",
            },
        }
        del outlet["address_source"]
        outlets.append(outlet)

    dest = ROOT / "outlets.json"
    dest.write_text(json.dumps({"brand": "Brik Oven", "seed": 2016, "count": len(outlets), "outlets": outlets}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(outlets)} outlets to {dest}")
    for o in outlets:
        print(f"  {o['id']} {o['area']:<18} {o['total_tables']:2d} tables | {o['total_seats']:3d} seats | unlimited={o['unlimited_pizza']}")


if __name__ == "__main__":
    main()
