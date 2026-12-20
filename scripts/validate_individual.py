"""Interactive CLI smoke runner displaying live output of each GoodFood Hearth tool individually.

Usage:
    python scripts/validate_individual.py
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import dispatch_tool


def show(label: str, name: str, args: dict) -> dict:
    res = dispatch_tool(name, args)
    print(f"\n=== [{label}] {name} ===")
    print(f"ok={res['ok']} | thought={res['thought_note']}")
    if res["card_hint"]:
        print(f"card_hint={res['card_hint'].get('type')}")
    if not res["ok"]:
        print(f"error={res['error']}")
    else:
        preview = json.dumps(res["data"], indent=2, ensure_ascii=False, default=str)
        print(preview[:650] + ("\n  ... (truncated)" if len(preview) > 650 else ""))
    return res


def main() -> None:
    tomorrow = (date.today() + timedelta(days=7)).isoformat()
    show("1. Discovery", "search_restaurants", {"city": "Bengaluru", "area": "Indiranagar", "limit": 2})
    show("2. Details", "get_restaurant_details", {"venue_id_or_slug": "indiranagar"})
    show("3. Hybrid Menu", "search_menu_items", {"query": "vegan cashew pizza", "limit": 3})
    show("4. BM25 Fallback", "search_menu_items", {"query": "garlic bread", "limit": 3, "force_bm25": True})
    show("5. Offers", "get_offers_and_programs", {"venue_id_or_slug": "whitefield", "promo_type": "offer"})
    show("6. Memory", "recall_memory", {"user_id": "+919845011111", "query": "dairy friend"})
    show("7. Guardrail", "dietary_guardrail_check", {
        "menu_item_codes": ["PIZ-003", "APP-001", "VGN-007"],
        "subject_profiles": ["companion Rohan is lactose-intolerant / dairy-free"],
    })
    show("8. Availability", "check_availability", {"venue_id_or_slug": "indiranagar", "booking_date": tomorrow, "slot": "20:00", "party_size": 4})
    show("9. Tickets", "check_support_tickets", {"user_id": "+919845066666"})
    print("\nDone! Run full pytest suite for write/concurrency/reaction policy validation.")


if __name__ == "__main__":
    main()
