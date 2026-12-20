"""Build the cleaned GoodFood Hearth dataset from raw data/brikoven/*.json.

Raw data/brikoven/ stays untouched as reference. Outputs go to data/goodfood_hearth/:
  - venues.json        (62 outlets: 14 real BLR + 10 virtual BLR + 19 CHN + 19 HYD)
  - menu_items.json    (197 manually cleaned & prose-enriched items)
  - menu_chunks.json   (30 category-level semantic chunks, strictly separated)
  - promotions.json    (cleaned offers & programs; catering deferred out of V1)
  - seed_scenarios.json (Aarav + 5 diverse personas, threads, receipts, tickets)

Run:
    python scripts/build_dataset.py
"""

from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "brikoven"
OUT_DIR = ROOT / "data" / "goodfood_hearth"
IST = timezone(timedelta(hours=5, minutes=30))

BRAND_NAME = "GoodFood Hearth"
SEED = 2026

# New virtual locations duplicating realistic templates across BLR / CHN / HYD.
VIRTUAL_LOCATIONS: dict[str, list[dict[str, Any]]] = {
    "Bengaluru": [
        {"area": "Jayanagar", "slug": "jayanagar", "pincode": "560011", "address": "11th Main, 4th Block, Jayanagar, Bengaluru 560011", "unlimited": False, "template": "hsr"},
        {"area": "Malleshwaram", "slug": "malleshwaram", "pincode": "560003", "address": "8th Cross, Sampige Road, Malleshwaram, Bengaluru 560003", "unlimited": False, "template": "jp-nagar"},
        {"area": "Hebbal", "slug": "hebbal", "pincode": "560024", "address": "Outer Ring Road, Nagawara, Hebbal, Bengaluru 560024", "unlimited": True, "template": "manyata"},
        {"area": "Ulsoor", "slug": "ulsoor", "pincode": "560008", "address": "Halasuru Lake Road, Ulsoor, Bengaluru 560008", "unlimited": False, "template": "church-street"},
        {"area": "Sadashivanagar", "slug": "sadashivanagar", "pincode": "560080", "address": "Sankey Road, Sadashivanagar, Bengaluru 560080", "unlimited": False, "template": "palace-road"},
        {"area": "Rajajinagar", "slug": "rajajinagar", "pincode": "560010", "address": "Dr Rajkumar Road, 2nd Block, Rajajinagar, Bengaluru 560010", "unlimited": True, "template": "kanakapura"},
        {"area": "BTM Layout", "slug": "btm-layout", "pincode": "560076", "address": "16th Main, 2nd Stage, BTM Layout, Bengaluru 560076", "unlimited": True, "template": "hsr"},
        {"area": "Marathahalli", "slug": "marathahalli", "pincode": "560037", "address": "HAL Old Airport Road, Marathahalli, Bengaluru 560037", "unlimited": True, "template": "whitefield"},
        {"area": "MG Road", "slug": "mg-road", "pincode": "560001", "address": "24, Mahatma Gandhi Road, Bengaluru 560001", "unlimited": False, "template": "indiranagar"},
        {"area": "Yelahanka", "slug": "yelahanka", "pincode": "560064", "address": "New Town Main Road, Yelahanka, Bengaluru 560064", "unlimited": True, "template": "vidyaranyapura"},
    ],
    "Chennai": [
        {"area": "Nungambakkam", "slug": "chn-nungambakkam", "pincode": "600034", "address": "18, Khader Nawaz Khan Road, Nungambakkam, Chennai 600034", "unlimited": False, "template": "indiranagar"},
        {"area": "Adyar", "slug": "chn-adyar", "pincode": "600020", "address": "2nd Main Road, Gandhi Nagar, Adyar, Chennai 600020", "unlimited": False, "template": "koramangala"},
        {"area": "Velachery", "slug": "chn-velachery", "pincode": "600042", "address": "100 Feet Bypass Road, Velachery, Chennai 600042", "unlimited": True, "template": "whitefield"},
        {"area": "Anna Nagar", "slug": "chn-anna-nagar", "pincode": "600040", "address": "2nd Avenue, Anna Nagar East, Chennai 600040", "unlimited": False, "template": "palace-road"},
        {"area": "Besant Nagar", "slug": "chn-besant-nagar", "pincode": "600090", "address": "4th Avenue, Elliot's Beach Road, Besant Nagar, Chennai 600090", "unlimited": False, "template": "church-street"},
        {"area": "OMR Thoraipakkam", "slug": "chn-omr", "pincode": "600097", "address": "Rajiv Gandhi Salai, Thoraipakkam, OMR, Chennai 600097", "unlimited": True, "template": "sarjapur"},
        {"area": "Alwarpet", "slug": "chn-alwarpet", "pincode": "600018", "address": "TTK Road, Alwarpet, Chennai 600018", "unlimited": False, "template": "church-street"},
        {"area": "T. Nagar", "slug": "chn-t-nagar", "pincode": "600017", "address": "North Usman Road, T. Nagar, Chennai 600017", "unlimited": False, "template": "jp-nagar"},
        {"area": "Mylapore", "slug": "chn-mylapore", "pincode": "600004", "address": "Luz Church Road, Mylapore, Chennai 600004", "unlimited": False, "template": "akshay-nagar"},
        {"area": "Porur", "slug": "chn-porur", "pincode": "600116", "address": "Mount Poonamallee Road, Porur, Chennai 600116", "unlimited": True, "template": "bellandur"},
        {"area": "Thiruvanmiyur", "slug": "chn-thiruvanmiyur", "pincode": "600041", "address": "East Coast Road, Thiruvanmiyur, Chennai 600041", "unlimited": False, "template": "hsr"},
        {"area": "Sholinganallur", "slug": "chn-sholinganallur", "pincode": "600119", "address": "Elcot Avenue, Sholinganallur, Chennai 600119", "unlimited": True, "template": "manyata"},
        {"area": "Guindy", "slug": "chn-guindy", "pincode": "600032", "address": "Race Course Road, Guindy, Chennai 600032", "unlimited": False, "template": "aecs"},
        {"area": "Kilpauk", "slug": "chn-kilpauk", "pincode": "600010", "address": "New Avadi Road, Kilpauk, Chennai 600010", "unlimited": False, "template": "jp-nagar"},
        {"area": "Egmore", "slug": "chn-egmore", "pincode": "600008", "address": "Pantheon Road, Egmore, Chennai 600008", "unlimited": False, "template": "church-street"},
        {"area": "Perungudi", "slug": "chn-perungudi", "pincode": "600096", "address": "RMZ Millenia Enclave, Perungudi, Chennai 600096", "unlimited": True, "template": "whitefield"},
        {"area": "Ambattur", "slug": "chn-ambattur", "pincode": "600053", "address": "OT Main Road, Ambattur, Chennai 600053", "unlimited": False, "template": "vidyaranyapura"},
        {"area": "Royapettah", "slug": "chn-royapettah", "pincode": "600014", "address": "Whites Road, Royapettah, Chennai 600014", "unlimited": False, "template": "hsr"},
        {"area": "Chromepet", "slug": "chn-chromepet", "pincode": "600044", "address": "GST Road, Chromepet, Chennai 600044", "unlimited": True, "template": "kanakapura"},
    ],
    "Hyderabad": [
        {"area": "Jubilee Hills", "slug": "hyd-jubilee-hills", "pincode": "500033", "address": "Road No. 36, Jubilee Hills, Hyderabad 500033", "unlimited": False, "template": "indiranagar"},
        {"area": "Banjara Hills", "slug": "hyd-banjara-hills", "pincode": "500034", "address": "Road No. 12, Banjara Hills, Hyderabad 500034", "unlimited": False, "template": "church-street"},
        {"area": "Gachibowli", "slug": "hyd-gachibowli", "pincode": "500032", "address": "Biodiversity Junction, Gachibowli, Hyderabad 500032", "unlimited": True, "template": "whitefield"},
        {"area": "Kondapur", "slug": "hyd-kondapur", "pincode": "500084", "address": "Botanical Garden Road, Kondapur, Hyderabad 500084", "unlimited": True, "template": "bellandur"},
        {"area": "Madhapur", "slug": "hyd-madhapur", "pincode": "500081", "address": "Ayyappa Society Main Road, Madhapur, Hyderabad 500081", "unlimited": False, "template": "koramangala"},
        {"area": "Hitech City", "slug": "hyd-hitech-city", "pincode": "500081", "address": "Cyber Towers Avenue, Hitech City, Hyderabad 500081", "unlimited": True, "template": "sarjapur"},
        {"area": "Begumpet", "slug": "hyd-begumpet", "pincode": "500016", "address": "Prakash Nagar, Begumpet, Hyderabad 500016", "unlimited": False, "template": "palace-road"},
        {"area": "Kompally", "slug": "hyd-kompally", "pincode": "500014", "address": "NH-44 Suchitra Road, Kompally, Hyderabad 500014", "unlimited": True, "template": "kanakapura"},
        {"area": "Manikonda", "slug": "hyd-manikonda", "pincode": "500089", "address": "Puppalguda Main Road, Manikonda, Hyderabad 500089", "unlimited": False, "template": "hsr"},
        {"area": "Financial District", "slug": "hyd-financial-district", "pincode": "500032", "address": "Nanakramguda IT Corridor, Financial District, Hyderabad 500032", "unlimited": True, "template": "manyata"},
        {"area": "Somajiguda", "slug": "hyd-somajiguda", "pincode": "500082", "address": "Raj Bhavan Road, Somajiguda, Hyderabad 500082", "unlimited": False, "template": "jp-nagar"},
        {"area": "Himayatnagar", "slug": "hyd-himayatnagar", "pincode": "500029", "address": "Street No. 8, Himayatnagar, Hyderabad 500029", "unlimited": False, "template": "aecs"},
        {"area": "Secunderabad", "slug": "hyd-secunderabad", "pincode": "500003", "address": "SD Road, Paradise Circle, Secunderabad, Hyderabad 500003", "unlimited": False, "template": "palace-road"},
        {"area": "Sainikpuri", "slug": "hyd-sainikpuri", "pincode": "500094", "address": "5th Avenue, Sainikpuri, Hyderabad 500094", "unlimited": False, "template": "akshay-nagar"},
        {"area": "Kokapet", "slug": "hyd-kokapet", "pincode": "500075", "address": "Neopolis Main Road, Kokapet, Hyderabad 500075", "unlimited": True, "template": "sarjapur"},
        {"area": "Nallagandla", "slug": "hyd-nallagandla", "pincode": "500019", "address": "Serilingampally Road, Nallagandla, Hyderabad 500019", "unlimited": False, "template": "jp-nagar"},
        {"area": "Ameerpet", "slug": "hyd-ameerpet", "pincode": "500016", "address": "Mythrivanam Enclave, Ameerpet, Hyderabad 500016", "unlimited": False, "template": "vidyaranyapura"},
        {"area": "Tolichowki", "slug": "hyd-tolichowki", "pincode": "500008", "address": "7 Tombs Road, Tolichowki, Hyderabad 500008", "unlimited": False, "template": "hsr"},
        {"area": "Kukatpally", "slug": "hyd-kukatpally", "pincode": "500072", "address": "KPHB Phase 3, Kukatpally, Hyderabad 500072", "unlimited": True, "template": "bellandur"},
    ],
}

# Explicit manual overrides for high-risk & sparse items audited in menu.json.
MANUAL_ITEM_OVERRIDES: dict[str, dict[str, Any]] = {
    "PIZ-003": {
        "prep_and_kitchen_notes": (
            "CONTAINS PARMESAN (dairy) despite having no mozzarella! Also contains wheat gluten "
            "(72-hr sourdough crust). Baked in a shared wood-fired deck oven. Guests avoiding dairy "
            "can request omission of Parmesan — kitchen confirmation required before ordering."
        ),
        "metadata_allergens": ["dairy", "gluten"],
        "tags_remove": ["lactose-free-available"],
        "tags_add": ["contains-parmesan", "no-mozzarella", "kitchen-check-for-dairy-free"],
    },
    "PIZ-004": {
        "prep_and_kitchen_notes": (
            "Contains mozzarella and feta (dairy), wheat gluten (72-hr sourdough crust), and spicy "
            "jalapeño. Baked in a shared deck oven. Cannot be made strictly dairy-free without "
            "substituting vegan cashew cheese (tree-nut allergen)."
        ),
        "metadata_allergens": ["dairy", "gluten", "chilli"],
        "tags_remove": ["lactose-free-available"],
        "tags_add": ["house-favorite", "signature"],
    },
    "PIZ-012": {
        "prep_and_kitchen_notes": (
            "Vegetarian (contains grilled baby eggplant — NO egg!). Contains mozzarella and feta "
            "(dairy), wheat gluten (sourdough crust), and bird's eye + green chilli. Shared deck oven."
        ),
        "metadata_allergens": ["dairy", "gluten", "chilli"],
    },
    "APP-001": {
        "prep_and_kitchen_notes": (
            "Brushed with dairy garlic butter prior to baking; contains wheat gluten (sourdough). "
            "Served with marinara dip. Ask kitchen to confirm olive-oil-only brush for dairy-free "
            "guests (NEEDS_STAFF_CHECK)."
        ),
        "metadata_allergens": ["dairy", "gluten"],
    },
    "VGN-007": {
        "prep_and_kitchen_notes": (
            "100% dairy-free & vegan: cashew-based vegan mozzarella and vegan feta. "
            "CONTAINS TREE NUTS (cashews). Contains wheat gluten (72-hr sourdough crust). "
            "Baked in a shared wood-fired deck oven that handles dairy cheeses."
        ),
        "metadata_allergens": ["nuts", "gluten"],
    },
    "DEL-001": {
        "full_description": "Artisanal naturally leavened sourdough loaf baked daily in our deck oven.",
        "prep_and_kitchen_notes": "Contains wheat gluten. Vegan base dough; sliced on shared bakery station (trace dairy/sesame cross-contact possible).",
        "metadata_allergens": ["gluten"],
    },
    "DEL-002": {
        "full_description": "Whole wheat naturally leavened sourdough loaf baked fresh daily.",
        "prep_and_kitchen_notes": "Contains wheat gluten. Vegan base dough; shared bakery station.",
        "metadata_allergens": ["gluten"],
    },
    "DEL-003": {
        "full_description": "Aromatic sourdough loaf folded with fresh rosemary and aged cheddar cheese.",
        "prep_and_kitchen_notes": "CONTAINS DAIRY (aged cheddar cheese) and wheat gluten. Baked fresh daily in our deck oven.",
        "metadata_allergens": ["dairy", "gluten"],
    },
    "DEL-004": {
        "full_description": "Soft sourdough loaf lightly sweetened with natural honey and rolled oats.",
        "prep_and_kitchen_notes": "Contains wheat gluten, oats, and honey (not suitable for strict vegans). Shared bakery station.",
        "metadata_allergens": ["gluten"],
    },
    "SMB-007": {
        "full_description": "Crispy chicken wings tossed in house fiery hot sauce, served with cool ranch dip.",
        "prep_and_kitchen_notes": "Fried in a shared fryer. Side ranch dip contains dairy (buttermilk/sour cream) and egg mayo.",
        "metadata_allergens": ["dairy", "egg", "chilli"],
    },
    "DIP-001": {
        "full_description": "Sweet-spicy house hot honey drizzle infused with red chillies.",
        "prep_and_kitchen_notes": "Contains honey (not vegan) and chilli. Naturally dairy-free and gluten-free.",
        "metadata_allergens": ["chilli"],
    },
    "DIP-002": {
        "full_description": "Fresh basil pesto dip blended with olive oil, garlic, toasted nuts, and aged Parmesan.",
        "prep_and_kitchen_notes": "CONTAINS TREE NUTS (pine nuts/cashews) AND DAIRY (Parmesan cheese). High allergen risk for nut or dairy allergies.",
        "metadata_allergens": ["nuts", "dairy"],
    },
    "DIP-003": {
        "full_description": "Slow-simmered San Marzano tomato marinara dipping sauce with garlic and basil.",
        "prep_and_kitchen_notes": "Tomato-based sauce, naturally dairy-free and gluten-free (confirm kitchen scoop free of cheese garnish).",
        "metadata_allergens": [],
    },
    "DIP-004": {
        "full_description": "Creamy herb ranch dipping sauce made with buttermilk, sour cream, mayo, and dill.",
        "prep_and_kitchen_notes": "CONTAINS DAIRY (buttermilk, sour cream) and egg (mayonnaise).",
        "metadata_allergens": ["dairy", "egg"],
    },
    "DIP-005": {
        "full_description": "Rich crumbled blue cheese dipping sauce blended with cream and herbs.",
        "prep_and_kitchen_notes": "CONTAINS DAIRY (blue cheese, cream).",
        "metadata_allergens": ["dairy"],
    },
    "DIP-006": {
        "full_description": "Tangy house fermented chilli hot sauce side dip.",
        "prep_and_kitchen_notes": "Vegan and dairy-free; contains chilli heat.",
        "metadata_allergens": ["chilli"],
    },
    "DIP-007": {
        "full_description": "Whipped fresh mint and Greek-style feta cheese dipping sauce.",
        "prep_and_kitchen_notes": "CONTAINS DAIRY (feta cheese / yogurt base).",
        "metadata_allergens": ["dairy"],
    },
    "DIP-008": {
        "full_description": "Extra-virgin olive oil infused with toasted garlic and red chilli flakes.",
        "prep_and_kitchen_notes": "Vegan, dairy-free, nut-free, gluten-free. Mild-medium chilli heat.",
        "metadata_allergens": ["chilli"],
    },
    "DIP-009": {
        "full_description": "House wood-smoked olive oil drizzle for crusts and salads.",
        "prep_and_kitchen_notes": "Vegan, dairy-free, nut-free, gluten-free.",
        "metadata_allergens": [],
    },
    "BEV-004": {
        "full_description": "Ceremonial iced matcha latte whisked with chilled cow's milk and natural honey.",
        "prep_and_kitchen_notes": "CONTAINS DAIRY (milk) and honey (not vegan). Ask staff for plant-milk swap if needed.",
        "metadata_allergens": ["dairy"],
    },
    "BF-001": {
        "full_description": "Thick-cut house sourdough toastie griddled with nutty browned butter.",
        "prep_and_kitchen_notes": "CONTAINS DAIRY (brown butter) and wheat gluten (sourdough).",
        "metadata_allergens": ["dairy", "gluten"],
    },
}

# Items spotlighted as seasonal/new launches for the Menu Launch flow.
NEW_LAUNCH_NAMES = {
    "Smokey Marzano",
    "Vegan Margherita",
    "Stracciatello",
    "Classic Tiramisu",
    "Burrata",
}

DAIRY_RE = re.compile(
    r"\b(cheese|cheddar|mozzarella|parmesan|feta|burrata|stracciat\w*|ricotta|bocconcini|"
    r"butter|cream|milk|mascarpone|curd|yogurt|ghee|ice cream|gelato|milkshake|shake|"
    r"latte|cappuccino|cortado|flat white|macchiato|mocha|paneer|pecorino|gorgonzola|"
    r"gouda|provolone|fontina|swiss|brioche|whey|custard|sundae|hot chocolate|chocolate sauce)\b",
    re.I,
)
NUT_RE = re.compile(
    r"\b(almond|cashew|walnut|pistachio|hazelnut|pecan|peanut|pine nut|pesto|praline|nutella|gianduja|marzipan)\b",
    re.I,
)
EGG_RE = re.compile(r"\b(egg|eggs|mayo|mayonnaise|aioli|meringue|tiramisu|hollandaise|brioche|beignet)\b", re.I)
GLUTEN_RE = re.compile(
    r"\b(sourdough|bread|pizza|calzone|focaccia|bagel|toast|toastie|sandwich|bun|flour|wheat|"
    r"croissant|brioche|biscuit|ladyfinger|savoiardi|beignet|tart|cake|cookie|brownie|cracker|crouton|malt)\b",
    re.I,
)
CHILLI_RE = re.compile(r"\b(chilli|chili|jalape[nñ]o|bird's eye|spicy|hot sauce|sriracha|tabasco|peri peri|habanero)\b", re.I)
HONEY_RE = re.compile(r"\bhoney\b", re.I)


def slugify_chunk(category: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", category.lower()).strip("_")


def build_venues() -> list[dict[str, Any]]:
    raw = json.loads((RAW_DIR / "outlets.json").read_text(encoding="utf-8"))
    real_outlets = raw["outlets"]
    templates = {o["slug"]: o for o in real_outlets}
    venues: list[dict[str, Any]] = []
    rng = random.Random(SEED)

    for idx, o in enumerate(real_outlets, start=1):
        code = f"GFH-BLR-{idx:02d}"
        name = o["name"].replace("Brik Oven", BRAND_NAME)
        place_id = f"GFH_BLR_{re.sub(r'[^A-Z0-9]+', '_', o['slug'].upper())}"
        if o["slug"] == "church-street":
            place_id = "CHURCH_STREET_GFH"
        venues.append({
            "venue_code": code,
            "slug": o["slug"],
            "name": name,
            "city": "Bengaluru",
            "area": o["area"],
            "address": o["address"],
            "pincode": o.get("pincode"),
            "phone": o.get("phone"),
            "format": o.get("format", "neighborhood"),
            "open_hours": o.get("open_hours", "11:00-23:00"),
            "avg_cost_for_two_inr": o.get("avg_cost_for_two_inr", 1200),
            "rating": o.get("rating", 4.4),
            "outdoor": bool(o.get("outdoor", False)),
            "parking": bool(o.get("parking", False)),
            "wheelchair_accessible": bool(o.get("wheelchair_accessible", False)),
            "unlimited_pizza": bool(o.get("unlimited_pizza", False)),
            "programs": list(o.get("programs", [])),
            "tags": list(o.get("tags", [])),
            "capacity": o["capacity"],
            "max_single_table": o["max_single_table"],
            "zones": list(o.get("zones", ["indoor"])),
            "tables": list(o["tables"]),
            "google_place_id": place_id,
            "is_virtual": False,
            "source_template_slug": o["slug"],
            "notes": o.get("notes", "").replace("Brik Oven", BRAND_NAME),
        })

    city_prefix = {"Bengaluru": "BLR", "Chennai": "CHN", "Hyderabad": "HYD"}
    city_counter = {"Bengaluru": len(real_outlets), "Chennai": 0, "Hyderabad": 0}
    phone_prefix = {"Bengaluru": "+91 80471", "Chennai": "+91 44471", "Hyderabad": "+91 40471"}

    for city, locs in VIRTUAL_LOCATIONS.items():
        for loc in locs:
            city_counter[city] += 1
            num = city_counter[city]
            tmpl = templates[loc["template"]]
            programs = [p for p in tmpl.get("programs", []) if p != "wine"]
            if loc["unlimited"] and "unlimited-pizza" not in programs:
                programs.append("unlimited-pizza")
            if not loc["unlimited"] and "unlimited-pizza" in programs:
                programs.remove("unlimited-pizza")

            rating = round(max(4.1, min(4.8, tmpl.get("rating", 4.4) + rng.uniform(-0.15, 0.15))), 2)
            cost = int(round((tmpl.get("avg_cost_for_two_inr", 1200) + rng.randint(-100, 150)) / 50) * 50)
            place_id = f"GFH_{city_prefix[city]}_{re.sub(r'[^A-Z0-9]+', '_', loc['area'].upper())}"

            venues.append({
                "venue_code": f"GFH-{city_prefix[city]}-{num:02d}",
                "slug": loc["slug"],
                "name": f"{BRAND_NAME} — {loc['area']}",
                "city": city,
                "area": loc["area"],
                "address": loc["address"],
                "pincode": loc["pincode"],
                "phone": f"{phone_prefix[city]}{num:04d}",
                "format": "neighborhood" if tmpl.get("format") == "flagship" else tmpl.get("format", "neighborhood"),
                "open_hours": tmpl.get("open_hours", "11:00-23:00"),
                "avg_cost_for_two_inr": cost,
                "rating": rating,
                "outdoor": bool(tmpl.get("outdoor", False)),
                "parking": bool(tmpl.get("parking", False)),
                "wheelchair_accessible": bool(tmpl.get("wheelchair_accessible", False)),
                "unlimited_pizza": bool(loc["unlimited"]),
                "programs": programs,
                "tags": [t for t in tmpl.get("tags", []) if t not in ("flagship", "est-2016")] + [city.lower()],
                "capacity": tmpl["capacity"],
                "max_single_table": tmpl["max_single_table"],
                "zones": list(tmpl.get("zones", ["indoor"])),
                "tables": list(tmpl["tables"]),
                "google_place_id": place_id,
                "is_virtual": True,
                "source_template_slug": loc["template"],
                "notes": f"Virtual {city} outlet modeled on {loc['template']} layout.",
            })

    return venues


def _infer_metadata_allergens(item: dict[str, Any], text_blob: str, is_vegan: bool) -> list[str]:
    found = {a.lower().strip() for a in (item.get("allergens") or []) if a}
    # Normalize synonyms
    if "milk" in found:
        found.discard("milk")
        found.add("dairy")
    if "wheat" in found:
        found.discard("wheat")
        found.add("gluten")

    # Strip eggplant before egg regex check!
    safe_blob = re.sub(r"\beggplants?\b", "", text_blob, flags=re.I)

    if not is_vegan and DAIRY_RE.search(safe_blob):
        found.add("dairy")
    if NUT_RE.search(safe_blob):
        found.add("nuts")
    if not is_vegan and EGG_RE.search(safe_blob):
        found.add("egg")
    if GLUTEN_RE.search(safe_blob) and item.get("category") not in ("Deli - Cheeses", "Dips & Dressings"):
        found.add("gluten")
    if CHILLI_RE.search(safe_blob):
        found.add("chilli")

    # Category defaults
    cat = item.get("category", "")
    if cat in ("Wood-Fired Sourdough Pizzas", "Vegan Pizzas", "Calzones", "Garlic Breads",
               "Vegan Garlic Breads", "Stuffed Garlic Breads", "Focaccia Sandwiches",
               "Breakfast - Bagel Bar", "Breakfast - Toasties", "Breakfast - Sourdough Sandwiches",
               "Breakfast - Beignets", "Deli - Sourdough Breads", "Deli - Regular Breads"):
        found.add("gluten")
    if cat in ("Deli - Cheeses", "Shakes", "Signature Hot Chocolates", "Sundaes"):
        found.add("dairy")
    if cat == "Vegan Pizzas":
        # House vegan mozzarella/feta is cashew-based.
        found.add("nuts")
        found.discard("dairy")
    if cat == "Wine - By The Bottle" or cat.startswith("Wine - "):
        found.add("sulfites")
    return sorted(found)


def _build_prep_notes(item: dict[str, Any], allergens: list[str], is_vegan: bool) -> str:
    notes: list[str] = []
    cat = item.get("category", "")
    desc = item.get("description", "") or ""
    blob = f"{item['name']} {desc}"

    if cat in ("Wood-Fired Sourdough Pizzas", "Calzones"):
        notes.append("72-hr fermented wheat sourdough baked in a shared wood-fired deck oven.")
    elif cat == "Vegan Pizzas":
        notes.append("Plant-based cashew mozzarella/feta (dairy-free, CONTAINS TREE NUTS). Baked in a shared wood-fired deck oven handling dairy.")
    elif cat == "Garlic Breads" or cat == "Stuffed Garlic Breads":
        notes.append("Brushed with dairy garlic butter before baking; request olive-oil-only brush for dairy-free checks.")
    elif cat == "Vegan Garlic Breads":
        notes.append("Olive-oil herb brush with plant-based toppings; shared deck oven and bakery prep.")
    elif cat.startswith("Wine - "):
        notes.append("Indiranagar wine bar only. Served strictly to guests aged 21+. Contains sulfites.")
    elif cat == "Deli - Cheeses":
        notes.append("House-made daily from fresh local cow's milk (dairy).")
    elif cat in ("Shakes", "Sundaes", "Signature Hot Chocolates"):
        notes.append("Dairy-based beverage/dessert made with cow's milk and/or cream.")
    elif cat == "Desserts":
        if "tiramisu" in blob.lower():
            notes.append("Contains mascarpone cheese (dairy), raw/pasteurized egg, espresso, and wheat ladyfingers (gluten).")
        elif "cheesecake" in blob.lower():
            notes.append("Contains cream cheese (dairy), wheat crust (gluten), and may include egg/gelatin.")
        else:
            notes.append("Prepared in a shared pastry station handling dairy, eggs, nuts, and wheat gluten.")
    elif cat == "Small Bites":
        notes.append("Prepared in a shared kitchen/fryer handling gluten and dairy.")
    elif cat == "Coffees" and re.search(r"latte|cappuccino|cortado|flat white|macchiato|mocha", blob, re.I):
        notes.append("Prepared with cow's milk by default; confirm plant-milk alternative with barista.")
    elif cat.startswith("Breakfast - "):
        notes.append("Shared morning griddle/toaster handling dairy butter, eggs, and wheat sourdough.")

    if "honey" in blob.lower() or HONEY_RE.search(blob):
        notes.append("Contains honey (not suitable for strict vegans).")
    if is_vegan and "dairy" in allergens:
        allergens.remove("dairy")
    if not notes:
        if allergens:
            notes.append(f"Kitchen metadata notes: {', '.join(allergens)}. Confirm severe allergies with staff.")
        else:
            notes.append("Prepared in a shared kitchen; confirm severe allergies with outlet staff.")
    return " ".join(notes)


def build_menu() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw = json.loads((RAW_DIR / "menu.json").read_text(encoding="utf-8"))
    cleaned_items: list[dict[str, Any]] = []
    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for it in raw["items"]:
        code = it["id"]
        override = MANUAL_ITEM_OVERRIDES.get(code, {})
        cat = it["category"]
        name = it["name"]
        desc = (override.get("full_description") or it.get("description") or "").strip()
        is_vegan = (it.get("dietary") == "vegan") or ("vegan" in cat.lower())
        tags = list(it.get("tags") or [])
        for rem in override.get("tags_remove", []):
            if rem in tags:
                tags.remove(rem)
        for add in override.get("tags_add", []):
            if add not in tags:
                tags.append(add)

        if "metadata_allergens" in override:
            allergens = list(override["metadata_allergens"])
        else:
            allergens = _infer_metadata_allergens(it, f"{name} {desc}", is_vegan)

        prep_notes = override.get("prep_and_kitchen_notes") or _build_prep_notes(it, allergens, is_vegan)

        img = f"/assets/brikoven/{it['image'].removeprefix('assets/')}" if it.get("image") else None
        cat_img = f"/assets/brikoven/{it['category_image'].removeprefix('assets/')}" if it.get("category_image") else None

        outlets_scope = it.get("outlets", "all")
        if cat.startswith("Wine - "):
            outlets_scope = ["indiranagar"]

        is_new_launch = name in NEW_LAUNCH_NAMES
        if is_new_launch and "new-launch" not in tags:
            tags.append("new-launch")

        item_doc = {
            "item_code": code,
            "chunk_key": slugify_chunk(cat),
            "name": name,
            "category": cat,
            "subcategory": it.get("subcategory"),
            "menu_section": it.get("menu_section", "dine_in"),
            "full_description": desc,
            "prep_and_kitchen_notes": prep_notes,
            "price_inr": it.get("price_inr"),
            "prices": it.get("prices"),
            "dietary": "vegan" if is_vegan else it.get("dietary", "veg"),
            "metadata_allergens": allergens,
            "tags": tags,
            "recommended_add_on": it.get("recommended_add_on"),
            "nutrition": it.get("nutrition"),
            "outlets_scope": outlets_scope,
            "tax_note": it.get("tax_note", "exclusive_of_taxes"),
            "image_url": img,
            "category_image_url": cat_img,
            "is_new_launch": is_new_launch,
        }
        cleaned_items.append(item_doc)
        by_category[cat].append(item_doc)

    # Build strictly separated category-level semantic chunks (30 chunks).
    chunks: list[dict[str, Any]] = []
    for cat in sorted(by_category.keys()):
        items = by_category[cat]
        key = slugify_chunk(cat)
        section = items[0]["menu_section"]
        diet_set = sorted({i["dietary"] for i in items})
        allergy_set = sorted({a for i in items for a in i["metadata_allergens"]})
        item_lines = []
        for i in items:
            price = f"INR {i['price_inr']}" if i["price_inr"] else ""
            item_lines.append(f"- {i['name']} ({i['dietary']}, {price}): {i['full_description']}")
        chunk_text = (
            f"{BRAND_NAME} Menu Category: {cat} (section: {section}). "
            f"Contains {len(items)} items. Dietary options: {', '.join(diet_set)}. "
            f"Common allergens noted: {', '.join(allergy_set) if allergy_set else 'none listed'}.\n"
            + "\n".join(item_lines)
        )
        chunks.append({
            "chunk_key": key,
            "category": cat,
            "menu_section": section,
            "title": cat,
            "chunk_text": chunk_text,
            "item_ids": [i["item_code"] for i in items],
            "item_count": len(items),
        })

    return cleaned_items, chunks


def build_promotions(venues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    raw = json.loads((RAW_DIR / "offers.json").read_text(encoding="utf-8"))
    unlimited_slugs = sorted([v["slug"] for v in venues if v["unlimited_pizza"]])
    promos: list[dict[str, Any]] = []

    for off in raw.get("offers", []):
        slugs = unlimited_slugs if off["slug"] == "unlimited-pizza" else off.get("eligible_outlet_slugs", "all")
        promos.append({
            "promo_code": off["id"],
            "kind": "offer",
            "title": off["title"],
            "tagline": off.get("tagline", ""),
            "price_inr": off.get("price_inr"),
            "price_note": off.get("price_note", ""),
            "schedule": off.get("schedule", ""),
            "terms": [
                t.replace("all 14 Brik Oven Bengaluru outlets", f"all {len(venues)} {BRAND_NAME} outlets")
                 .replace("Brik Oven Bengaluru", BRAND_NAME)
                 .replace("Brik Oven", BRAND_NAME)
                for t in off.get("terms", [])
            ],
            "details": {k: v for k, v in off.items() if k in ("pricing_tiers", "flavors", "flavors_count")},
            "eligible_outlet_slugs": slugs,
        })

    for prg in raw.get("programs", []):
        promos.append({
            "promo_code": prg["id"],
            "kind": "program",
            "title": prg["title"],
            "tagline": prg.get("summary", "").replace("Brik Oven", BRAND_NAME),
            "price_inr": None,
            "price_note": prg.get("note", "").replace("brikoven.com", "goodfoodhearth.in"),
            "schedule": ", ".join(prg.get("sessions", [])) or prg.get("days", ""),
            "terms": list(prg.get("includes", [])),
            "details": {k: v for k, v in prg.items() if k in ("perfect_for", "min_age_years", "optional_add_ons")},
            "eligible_outlet_slugs": prg.get("eligible_outlet_slugs", "all"),
        })
    return promos


def build_seed_scenarios() -> dict[str, Any]:
    now_ist = datetime.now(IST).replace(second=0, microsecond=0)

    def ts(days: int = 0, hour: int = 12, minute: int = 0) -> str:
        return (now_ist + timedelta(days=days)).replace(hour=hour, minute=minute).isoformat()

    users = [
        {
            "phone_or_handle": "+919845011111",
            "channel": "imessage",
            "name": "Aarav",
            "embers_points": 650,
            "promo_opt_in": True,
            "preferred_language": "en",
            "peer_card": {
                "home_city": "Bengaluru",
                "preferred_areas": ["Indiranagar", "Church Street"],
                "dietary_summary": ["vegetarian-friendly"],
                "companions_diet": [{"name": "Rohan", "restriction": "lactose-intolerant / dairy-free", "severity": "moderate"}],
                "favorite_dishes": ["The Anna", "Classic Tiramisu", "Margherita"],
                "emoji_affinity": 0.60,
                "rolling_summary": "Regular Bengaluru diner preferring quiet indoor corners at Indiranagar or Church Street. Often dines with Rohan who avoids dairy. Loves The Anna and Classic Tiramisu.",
            },
        },
        {
            "phone_or_handle": "+919845022222",
            "channel": "web",
            "name": "Meera",
            "embers_points": 320,
            "promo_opt_in": True,
            "preferred_language": "en",
            "peer_card": {
                "home_city": "Bengaluru",
                "preferred_areas": ["Koramangala", "HSR Layout"],
                "dietary_summary": ["strict vegan"],
                "companions_diet": [],
                "favorite_dishes": ["Vegan Margherita"],
                "emoji_affinity": 0.45,
                "rolling_summary": "Strict vegan diner (no dairy, eggs, or honey). Prefers outdoor tables.",
            },
        },
        {
            "phone_or_handle": "+919845033333",
            "channel": "imessage",
            "name": "Kabir",
            "embers_points": 180,
            "promo_opt_in": True,
            "preferred_language": "en",
            "peer_card": {
                "home_city": "Chennai",
                "preferred_areas": ["Nungambakkam", "Adyar"],
                "dietary_summary": ["severe tree-nut allergy (anaphylactic)"],
                "companions_diet": [],
                "favorite_dishes": ["Margherita"],
                "emoji_affinity": 0.30,
                "rolling_summary": "CRITICAL: severe tree-nut allergy (cashews, pine nuts, almonds). Always trigger kitchen relay note.",
            },
        },
        {
            "phone_or_handle": "+919845044444",
            "channel": "web",
            "name": "Ananya",
            "embers_points": 210,
            "promo_opt_in": True,
            "preferred_language": "en",
            "peer_card": {
                "home_city": "Hyderabad",
                "preferred_areas": ["Jubilee Hills", "Banjara Hills"],
                "dietary_summary": ["celiac / strict gluten-free"],
                "companions_diet": [],
                "favorite_dishes": [],
                "emoji_affinity": 0.35,
                "rolling_summary": "Strict gluten-free due to celiac disease. Avoid sourdough crusts and shared flour surfaces.",
            },
        },
        {
            "phone_or_handle": "+919845055555",
            "channel": "imessage",
            "name": "Vikram",
            "embers_points": 920,
            "promo_opt_in": True,
            "preferred_language": "en",
            "peer_card": {
                "home_city": "Bengaluru",
                "preferred_areas": ["Whitefield", "Bellandur"],
                "dietary_summary": [],
                "companions_diet": [],
                "favorite_dishes": ["BBQ Chicken", "Garlic Bread"],
                "emoji_affinity": 0.10,
                "rolling_summary": "Formal business diner, prefers crisp replies with zero emojis. Lapsed 28 days since last positive visit.",
            },
        },
        {
            "phone_or_handle": "+919845066666",
            "channel": "web",
            "name": "Divya",
            "embers_points": 140,
            "promo_opt_in": False,
            "preferred_language": "en",
            "peer_card": {
                "home_city": "Bengaluru",
                "preferred_areas": ["Koramangala"],
                "dietary_summary": [],
                "companions_diet": [],
                "favorite_dishes": [],
                "emoji_affinity": 0.50,
                "rolling_summary": "Had a recent 25-min wait delay at Koramangala; open high-severity ticket TK-2049.",
            },
        },
    ]

    memories = [
        {"user_phone": "+919845011111", "subject": "self", "category": "seating", "content": "Prefers a quiet indoor corner table away from the main speaker.", "confidence": 0.95},
        {"user_phone": "+919845011111", "subject": "Rohan", "category": "dietary", "content": "Friend Rohan is lactose-intolerant and cannot have cow milk, mozzarella, feta, butter, or parmesan.", "confidence": 0.96},
        {"user_phone": "+919845011111", "subject": "self", "category": "favorite_dish", "content": "Loves The Anna sourdough pizza and Classic Tiramisu at Church Street.", "confidence": 0.92},
        {"user_phone": "+919845022222", "subject": "self", "category": "dietary", "content": "Strict vegan — avoids dairy, eggs, honey, and animal rennet.", "confidence": 0.99},
        {"user_phone": "+919845033333", "subject": "self", "category": "allergy", "content": "Severe anaphylactic tree-nut allergy (cashews, pine nuts, almonds). Vegan cashew cheese is UNSAFE.", "confidence": 1.0},
        {"user_phone": "+919845044444", "subject": "self", "category": "allergy", "content": "Celiac disease — strictly gluten-free; cannot eat wheat sourdough crusts.", "confidence": 0.99},
        {"user_phone": "+919845055555", "subject": "self", "category": "tone", "content": "Prefers concise formal messages with zero emojis.", "confidence": 0.90},
    ]

    reservations = [
        {
            "booking_code": "GFH-IND-4821",
            "user_phone": "+919845011111",
            "venue_slug": "indiranagar",
            "guest_name": "Aarav",
            "booking_date": now_ist.date().isoformat(),
            "slot": "20:00",
            "party_size": 4,
            "status": "CONFIRMED",
            "dietary_note": "1 dairy-free guest (Rohan)",
            "occasion_note": "Friday dinner",
            "preferred_zone": "indoor",
        },
        {
            "booking_code": "GFH-CS-9914",
            "user_phone": "+919845011111",
            "venue_slug": "church-street",
            "guest_name": "Aarav",
            "booking_date": (now_ist - timedelta(days=1)).date().isoformat(),
            "slot": "12:00",
            "party_size": 2,
            "status": "COMPLETED",
            "dietary_note": None,
            "occasion_note": "Lunch",
            "preferred_zone": "indoor",
        },
        {
            "booking_code": "GFH-WF-3012",
            "user_phone": "+919845055555",
            "venue_slug": "whitefield",
            "guest_name": "Vikram",
            "booking_date": (now_ist - timedelta(days=28)).date().isoformat(),
            "slot": "13:00",
            "party_size": 3,
            "status": "COMPLETED",
            "dietary_note": None,
            "occasion_note": "Team lunch",
            "preferred_zone": "indoor",
        },
        {
            "booking_code": "GFH-KOR-2049",
            "user_phone": "+919845066666",
            "venue_slug": "koramangala",
            "guest_name": "Divya",
            "booking_date": now_ist.date().isoformat(),
            "slot": "19:30",
            "party_size": 2,
            "status": "COMPLETED",
            "dietary_note": None,
            "occasion_note": None,
            "preferred_zone": "indoor",
        },
    ]

    receipts = [
        {
            "receipt_code": "CS-9914",
            "booking_code": "GFH-CS-9914",
            "user_phone": "+919845011111",
            "venue_slug": "church-street",
            "total_inr": 1310,
            "embers_earned": 65,
            "paid_at": ts(days=-1, hour=12, minute=48),
            "items": [
                {"item_code": "PIZ-004", "qty": 1, "unit_price_inr": 420},
                {"item_code": "PIZ-003", "qty": 1, "unit_price_inr": 280},
                {"item_code": "APP-001", "qty": 1, "unit_price_inr": 190},
                {"item_code": "DES-005", "qty": 1, "unit_price_inr": 420},
            ],
        },
        {
            "receipt_code": "WF-3012",
            "booking_code": "GFH-WF-3012",
            "user_phone": "+919845055555",
            "venue_slug": "whitefield",
            "total_inr": 2190,
            "embers_earned": 110,
            "paid_at": ts(days=-28, hour=14, minute=10),
            "items": [
                {"item_code": "APP-001", "qty": 1, "unit_price_inr": 190},
            ],
        },
    ]

    conversations = [
        {
            "thread_key": "thread-discover-book",
            "user_phone": "+919845011111",
            "title": "Indiranagar · Table for 4",
            "subtitle": "Confirmed — dairy-free picks checked",
            "scenario_key": "discover_book",
            "mode": "concierge",
            "badge": "Active",
            "unread_count": 0,
            "messages": [
                {"sender": "user", "mode": "concierge", "text": "Need a table for 4 in Indiranagar around 8 PM. One friend can't have dairy.", "receipt_status": "read", "sentiment": "neutral"},
                {"sender": "agent", "mode": "concierge", "text": "Got you! Indiranagar has a quiet 4-top open at 8:00 PM. For your dairy-free friend, Vegan Margherita and Vegan Red Cotta clear dairy checks (heads up: Red Cotta uses cashew cheese). I'll ask the kitchen about Garlic Bread & Marinara.", "sentiment": "positive"},
                {"sender": "user", "mode": "concierge", "text": "Yes, go ahead!", "receipt_status": "read", "tapback": "❤️", "sentiment": "positive"},
            ],
        },
        {
            "thread_key": "thread-support-demo",
            "user_phone": "+919845066666",
            "title": "Support · Order Delay Follow-Up",
            "subtitle": "Ticket escalated to outlet manager",
            "scenario_key": "support_mode",
            "mode": "support",
            "badge": "Support",
            "unread_count": 1,
            "messages": [
                {"sender": "user", "mode": "support", "text": "Honestly disappointed tonight. Our pizza arrived lukewarm after waiting 25 minutes past the slot at Koramangala.", "receipt_status": "read", "sentiment": "negative"},
                {"sender": "agent", "mode": "support", "text": "I'm really sorry about that wait and that the pizza wasn't hot. I've escalated ticket TK-2049 directly to the shift manager — they will reach out within 10 minutes.", "sentiment": "neutral"},
            ],
        },
        {
            "thread_key": "thread-formal-demo",
            "user_phone": "+919845055555",
            "title": "Whitefield · Team Lunch",
            "subtitle": "Formal preference · zero emojis",
            "scenario_key": "abandoned_winback",
            "mode": "concierge",
            "badge": None,
            "unread_count": 0,
            "messages": [
                {"sender": "user", "mode": "concierge", "text": "Confirming lunch for 3 at Whitefield next Thursday at 13:00.", "receipt_status": "read", "sentiment": "neutral"},
            ],
        },
    ]

    offers = [
        {
            "user_phone": "+919845011111",
            "code": "EMBER-GB24",
            "tag": "EMBERS CIRCLE PERK",
            "title": "Unlimited Pizza + Garlic Bread on us",
            "perk_desc": "Complimentary Garlic Bread with Tue–Thu Unlimited Pizza (₹699 + 5% GST) at eligible GoodFood Hearth outlets.",
            "discount_meta": {"type": "free_item", "item_code": "APP-001"},
            "expires_at": ts(days=7, hour=23, minute=59),
        },
    ]

    tickets = [
        {
            "ticket_code": "TK-2049",
            "user_phone": "+919845066666",
            "venue_slug": "koramangala",
            "booking_code": "GFH-KOR-2049",
            "category": "wait_time_and_temperature",
            "severity": "high",
            "status": "ESCALATED",
            "sla_minutes": 10,
            "preferred_followup": "call",
            "summary": "25-min wait past slot and lukewarm pizza served at table. Review prompt withheld.",
            "assigned_to": "shift_manager",
        },
    ]

    feedback = [
        {
            "user_phone": "+919845011111",
            "booking_code": "GFH-CS-9914",
            "receipt_code": "CS-9914",
            "venue_slug": "church-street",
            "rating": 5,
            "sentiment": "positive",
            "comment": "Crust on The Anna was killer and the Tiramisu was honestly the best part. Super quick service too.",
            "review_link_clicked": False,
            "draft_snippet": "Stopped by GoodFood Hearth Church Street for lunch — sourdough crust on The Anna was spot on, service was quick, and Classic Tiramisu stole the show.",
        },
        {
            "user_phone": "+919845066666",
            "booking_code": "GFH-KOR-2049",
            "receipt_code": None,
            "venue_slug": "koramangala",
            "rating": 2,
            "sentiment": "negative",
            "comment": "25-minute wait past our slot and pizza arrived lukewarm.",
            "review_link_clicked": False,
            "draft_snippet": None,
        },
    ]

    attribution = [
        {"user_phone": "+919845011111", "booking_code": "GFH-CS-9914", "source_trigger": "USER_MESSAGE", "stage": "RECEIPT_INR", "revenue_inr": 1310},
        {"user_phone": "+919845011111", "booking_code": "GFH-IND-4821", "source_trigger": "USER_MESSAGE", "stage": "CONFIRMED", "revenue_inr": 0},
        {"user_phone": "+919845055555", "booking_code": "GFH-WF-3012", "source_trigger": "ABANDONED_INTENT", "stage": "RECEIPT_INR", "revenue_inr": 2190},
    ]

    return {
        "users": users,
        "memories": memories,
        "reservations": reservations,
        "receipts": receipts,
        "conversations": conversations,
        "offers": offers,
        "support_tickets": tickets,
        "feedback": feedback,
        "attribution_events": attribution,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    venues = build_venues()
    menu_items, menu_chunks = build_menu()
    promotions = build_promotions(venues)
    scenarios = build_seed_scenarios()

    (OUT_DIR / "venues.json").write_text(json.dumps({"brand": BRAND_NAME, "count": len(venues), "venues": venues}, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "menu_items.json").write_text(json.dumps({"brand": BRAND_NAME, "count": len(menu_items), "items": menu_items}, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "menu_chunks.json").write_text(json.dumps({"brand": BRAND_NAME, "count": len(menu_chunks), "chunks": menu_chunks}, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "promotions.json").write_text(json.dumps({"brand": BRAND_NAME, "count": len(promotions), "promotions": promotions}, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "seed_scenarios.json").write_text(json.dumps(scenarios, indent=2, ensure_ascii=False), encoding="utf-8")

    cities = defaultdict(int)
    for v in venues:
        cities[v["city"]] += 1
    print(f"Built GoodFood Hearth dataset in {OUT_DIR}:")
    print(f"  venues.json:        {len(venues)} ({dict(cities)}) | total tables={sum(len(v['tables']) for v in venues)}")
    print(f"  menu_items.json:    {len(menu_items)} | empty metadata_allergens={sum(1 for i in menu_items if not i['metadata_allergens'])} | new_launch={sum(1 for i in menu_items if i['is_new_launch'])}")
    print(f"  menu_chunks.json:   {len(menu_chunks)} category chunks")
    print(f"  promotions.json:    {len(promotions)}")
    print(f"  seed_scenarios.json: {len(scenarios['users'])} users, {len(scenarios['reservations'])} reservations, {len(scenarios['conversations'])} threads")


if __name__ == "__main__":
    main()
