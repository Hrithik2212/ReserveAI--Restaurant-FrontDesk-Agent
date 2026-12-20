# Brik Oven Bengaluru — Scraped Dataset & Brand Assets

Self-contained dataset scraped and organized from `https://www.brikoven.com/` for building a **Brik Oven**-branded reservation & concierge chatbot in a separate chat.

> **No application code was modified.** Everything lives cleanly under `data/brikoven/`.

---

## Quick Stats
- **14 Bengaluru outlets** (`outlets.json`) — **205 tables / 776 seats** total (deterministic realistic table layouts, `seed=2016`), including the exact **6 Unlimited Pizza outlets**.
- **197 real menu items** (`menu.json`) transcribed directly from Brik Oven's official printed menu pages:
  - Dine-in All-Day (Deli, Garlic Breads, Stuffed Garlic Breads, Small Bites, Dips, Salads, **28 Wood-Fired Sourdough Pizzas**, **2 Calzones**, **Vegan Menu**, Hot Chocolates, 10 Coffees, 5 Cold Brews & Matcha, 5 Craft Beverages, 7 Shakes, Cold Drinks & Kombucha, 6 Desserts, 4 Sundaes)
  - Focaccia Lunch Sandwiches (**6 sandwiches** with kcal & protein + Meal Combos)
  - Breakfast Menu (**8 Toasties**, 6 Sourdough Sandwiches, 7 Bagels, 2 Beignets + Add-ons)
  - Indiranagar Wine & Mead Menu (**6 Moonshine Meads**, 10 Cocktails/Sparkling, 10 House Wines, 13 Bottles/Sparkling)
- **80 individual studio-cropped dish photos** under `assets/dishes/` (pure white background, 512×512 square JPGs, visually verified with zero stray text/icons).
- **88 downloaded brand, menu-sheet, and gallery assets** tracked in `scrape_manifest.json`.

---

## Folder Structure

```text
data/brikoven/
├── README.md                  # This handoff guide
├── brand.json                 # Theme palette, fonts, taglines, craft story, Embers Circle loyalty, quotes, links
├── outlets.json               # 14 Bengaluru outlets + addresses, phones, offers & deterministic table inventories
├── menu.json                  # 197 real transcribed menu items + add-ons + provenance + image links
├── offers.json                # Unlimited Pizza (6 outlets), Focaccia lunch, Mini Pizza boxes, Deli, Brunch, Workshops
├── catering.json              # BrikMobile (2,000 kg wood-fired + Ooni tabletop) catering specs & contact
├── scrape_manifest.json       # Source URL -> local file mapping + dimensions + timestamps
├── assets/
│   ├── brand/                 # logo.png, icon_stamp.png, favicon.ico, decoded /reservation posters (reservation_01..13)
│   ├── dishes/                # 80 cropped 512x512 studio dish photos + _crop_manifest.json
│   ├── gallery/               # Real oven, pizza, deli mozzarella, BrikMobile catering, brunch & team photography
│   └── menu_pages/
│       ├── dine_in/           # page_01.jpg..page_24.jpg + promo_01.jpg..promo_02.jpg (Focaccia)
│       ├── breakfast/         # page_01.png..page_09.png
│       └── wine/              # wine_01.png..wine_05.png (Indiranagar)
└── scripts/
    ├── scrape_brikoven.py     # Re-download assets from brikoven.com
    ├── crop_dishes.py         # Re-crop the 80 studio dish images from menu_pages/
    ├── build_outlets.py       # Regenerate outlets.json with deterministic table layouts
    └── build_menu.py          # Regenerate menu.json
```

---

## Brand Theme Cheat Sheet (from `brand.json`)
Extracted directly from `https://www.brikoven.com/reservation` CSS:
- **Canvas (`--dough`):** `#FAFAFA`
- **Alt surface:** `#F3EFEA`
- **Primary ink (`--charcoal`):** `#232323`
- **Accent (`--brick` / `--brick-bg`):** `#823419` / `#843B1E`
- **Muted text (`--muted`):** `#5A5B5D`
- **Dark hero wash (`--oven-dark`):** `#2A1D17`
- **Typography:**
  - Display: `"Pitch Sans"` *(Google fallback: `Space Grotesk`)* — uppercase, tracked `0.08–0.14em`
  - Serif: `"Aesthet Nova"` / `"Alice"` *(Google fallback: `Alice`)*
  - Body: `"Uncut Sans"` *(Google fallback: `Inter`)*

---

## Data Provenance
Every outlet in `outlets.json` includes a `data_provenance` object:
- **`verified_brikoven_site`:** All 14 outlet names/slugs, 10 exact street addresses & phones (from homepage `/`), 6 Unlimited Pizza outlets, menu items & exact INR prices, Embers Circle loyalty, offers, BrikMobile catering, brand theme & copy.
- **`verified_public_listing`:** Locality addresses for JP Nagar, AECS Layout, Vidyaranyapura, and Akshay Nagar.
- **`estimated_from_public_listings`:** `open_hours`, `avg_cost_for_two_inr`, `rating`, and amenity booleans (`parking`, `outdoor`, `wheelchair_accessible`).
- **`generated_realistic_seed_2016`:** Per-outlet `tables` array (`table_id`, `seats`, `zone`, `combinable`), `total_tables`, and `total_seats`.

---

## Suggested Prompt to Start Your Next Chat
> "Use the dataset in `data/brikoven/` (`brand.json`, `outlets.json`, `menu.json`, `offers.json`, `catering.json`, and `assets/`) to rebrand and remodel this reservation chatbot exclusively for Brik Oven Bengaluru, with table-level booking, menu browsing with dish photos, outlet offers (Unlimited Pizza, Focaccia lunch, Mini Pizzas), and BrikMobile catering inquiries."
