"""Crop individual studio dish/product photos from Brik Oven menu pages.

Uses carefully chosen normalized bounding boxes (avoiding titles, divider lines,
and caption text) followed by connected white-background trimming with clean
padding onto a white canvas. Produces 80 crisp individual product images under
data/brikoven/assets/dishes/ and a visual verification contact sheet.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageChops, ImageOps

ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT / "assets" / "menu_pages"
OUT = ROOT / "assets" / "dishes"

# (slug, source_rel_path, (left_frac, top_frac, right_frac, bottom_frac), pad_px, square_canvas)
CROPS: List[Tuple[str, str, Tuple[float, float, float, float], int, bool]] = [
    # --- DELI (dine_in/page_02.jpg) ---
    ("deli-fresh-mozzarella", "dine_in/page_02.jpg", (0.58, 0.50, 0.90, 0.65), 24, True),
    ("deli-sesame-bagel", "dine_in/page_02.jpg", (0.11, 0.76, 0.33, 0.92), 24, True),

    # --- WOOD-FIRED PIZZAS: page_08 (3x2, center-bottom empty quote) ---
    ("pizza-margherita", "dine_in/page_08.jpg", (0.04, 0.16, 0.32, 0.34), 18, True),
    ("pizza-margherita-2-0", "dine_in/page_08.jpg", (0.36, 0.16, 0.64, 0.34), 18, True),
    ("pizza-marinara", "dine_in/page_08.jpg", (0.68, 0.16, 0.96, 0.323), 18, True),
    ("pizza-the-anna", "dine_in/page_08.jpg", (0.04, 0.512, 0.282, 0.67), 18, True),
    ("pizza-quattro-formaggi", "dine_in/page_08.jpg", (0.68, 0.52, 0.96, 0.68), 18, True),

    # --- WOOD-FIRED PIZZAS: page_09 (3x2) ---
    ("pizza-smokey-marzano", "dine_in/page_09.jpg", (0.04, 0.15, 0.32, 0.33), 18, True),
    ("pizza-red-cotta", "dine_in/page_09.jpg", (0.36, 0.15, 0.64, 0.33), 18, True),
    ("pizza-hawaiian", "dine_in/page_09.jpg", (0.68, 0.165, 0.912, 0.33), 18, True),
    ("pizza-farm-house", "dine_in/page_09.jpg", (0.04, 0.50, 0.32, 0.66), 18, True),
    ("pizza-shrooms-veg", "dine_in/page_09.jpg", (0.36, 0.50, 0.64, 0.66), 18, True),
    ("pizza-massive-vibe", "dine_in/page_09.jpg", (0.68, 0.50, 0.96, 0.66), 18, True),

    # --- WOOD-FIRED PIZZAS: page_10 (3x2, center-bottom illustration) ---
    ("pizza-diavola-veg", "dine_in/page_10.jpg", (0.04, 0.17, 0.32, 0.34), 18, True),
    ("pizza-stracciatello", "dine_in/page_10.jpg", (0.36, 0.17, 0.64, 0.34), 18, True),
    ("pizza-paneer-in-a-mood", "dine_in/page_10.jpg", (0.68, 0.17, 0.96, 0.322), 18, True),
    ("pizza-popeyes-paneer", "dine_in/page_10.jpg", (0.04, 0.525, 0.32, 0.67), 18, True),
    ("pizza-cabo", "dine_in/page_10.jpg", (0.68, 0.50, 0.96, 0.67), 18, True),

    # --- WOOD-FIRED PIZZAS: page_11 (3x2) ---
    ("pizza-bird-in-hand", "dine_in/page_11.jpg", (0.04, 0.17, 0.32, 0.33), 18, True),
    ("pizza-popeye-and-olive-oyl", "dine_in/page_11.jpg", (0.36, 0.17, 0.64, 0.33), 18, True),
    ("pizza-smoked-chicken-mushroom", "dine_in/page_11.jpg", (0.68, 0.17, 0.96, 0.33), 18, True),
    ("pizza-bbq-chicken", "dine_in/page_11.jpg", (0.04, 0.50, 0.32, 0.67), 18, True),
    ("pizza-ultra-marine", "dine_in/page_11.jpg", (0.36, 0.50, 0.64, 0.67), 18, True),
    ("pizza-pepperoni", "dine_in/page_11.jpg", (0.68, 0.515, 0.912, 0.67), 18, True),

    # --- WOOD-FIRED PIZZAS: page_12 (3x2) ---
    ("pizza-streaking-pigs", "dine_in/page_12.jpg", (0.04, 0.17, 0.32, 0.34), 18, True),
    ("pizza-oink-oink", "dine_in/page_12.jpg", (0.36, 0.17, 0.64, 0.34), 18, True),
    ("pizza-og", "dine_in/page_12.jpg", (0.68, 0.17, 0.96, 0.34), 18, True),
    ("pizza-diavola-nv", "dine_in/page_12.jpg", (0.04, 0.52, 0.28, 0.67), 18, True),
    ("pizza-shrooms-nv", "dine_in/page_12.jpg", (0.36, 0.50, 0.64, 0.67), 18, True),
    ("pizza-chimi-toro", "dine_in/page_12.jpg", (0.68, 0.52, 0.912, 0.67), 18, True),

    # --- CALZONES: page_13 (2 stacked) ---
    ("calzone-classic", "dine_in/page_13.jpg", (0.31, 0.27, 0.69, 0.42), 20, True),
    ("calzone-wingman", "dine_in/page_13.jpg", (0.31, 0.60, 0.69, 0.76), 20, True),

    # --- VEGAN PIZZAS: page_17 (3x2) ---
    ("vegan-pizza-margherita", "dine_in/page_17.jpg", (0.04, 0.20, 0.32, 0.38), 18, True),
    ("vegan-pizza-red-cotta", "dine_in/page_17.jpg", (0.36, 0.20, 0.64, 0.38), 18, True),
    ("vegan-pizza-marinara", "dine_in/page_17.jpg", (0.68, 0.20, 0.96, 0.38), 18, True),
    ("vegan-pizza-anna", "dine_in/page_17.jpg", (0.04, 0.555, 0.28, 0.71), 18, True),
    ("vegan-pizza-massive-vibe", "dine_in/page_17.jpg", (0.36, 0.54, 0.64, 0.71), 18, True),
    ("vegan-pizza-briks-farmhouse", "dine_in/page_17.jpg", (0.68, 0.555, 0.912, 0.71), 18, True),

    # --- HOT CHOCOLATES: page_18 ---
    ("bev-belgian-hot-chocolate", "dine_in/page_18.jpg", (0.13, 0.68, 0.39, 0.81), 20, True),
    ("bev-nutella-hot-chocolate", "dine_in/page_18.jpg", (0.60, 0.68, 0.86, 0.81), 20, True),

    # --- COFFEES: page_19 (5x2 grid) ---
    ("coffee-espresso", "dine_in/page_19.jpg", (0.05, 0.53, 0.20, 0.62), 16, True),
    ("coffee-cafe-latte", "dine_in/page_19.jpg", (0.24, 0.53, 0.39, 0.62), 16, True),
    ("coffee-long-black", "dine_in/page_19.jpg", (0.43, 0.53, 0.58, 0.62), 16, True),
    ("coffee-cappuccino", "dine_in/page_19.jpg", (0.62, 0.53, 0.77, 0.62), 16, True),
    ("coffee-mochaccino", "dine_in/page_19.jpg", (0.81, 0.53, 0.96, 0.62), 16, True),
    ("coffee-macchiato", "dine_in/page_19.jpg", (0.05, 0.70, 0.20, 0.79), 16, True),
    ("coffee-cortado", "dine_in/page_19.jpg", (0.24, 0.70, 0.39, 0.79), 16, True),
    ("coffee-affogato", "dine_in/page_19.jpg", (0.43, 0.70, 0.58, 0.79), 16, True),
    ("coffee-iced-latte", "dine_in/page_19.jpg", (0.62, 0.70, 0.77, 0.79), 16, True),
    ("coffee-iced-cappuccino", "dine_in/page_19.jpg", (0.81, 0.70, 0.96, 0.79), 16, True),

    # --- COLD BREWS & MATCHA: page_20 (3x2, center-bottom text) ---
    ("bev-classic-cold-brew", "dine_in/page_20.jpg", (0.06, 0.27, 0.30, 0.41), 20, True),
    ("bev-iced-matcha-latte", "dine_in/page_20.jpg", (0.38, 0.27, 0.62, 0.41), 20, True),
    ("bev-cold-brew-latte", "dine_in/page_20.jpg", (0.70, 0.27, 0.94, 0.41), 20, True),
    ("bev-vietnamese-iced-coffee", "dine_in/page_20.jpg", (0.06, 0.62, 0.30, 0.77), 20, True),
    ("bev-ginger-cheong-cold-brew", "dine_in/page_20.jpg", (0.70, 0.62, 0.94, 0.77), 20, True),

    # --- CRAFT BEVERAGES: page_21 (3x2, center-bottom illustration) ---
    ("bev-craft-lemonade", "dine_in/page_21.jpg", (0.06, 0.26, 0.30, 0.43), 20, True),
    ("bev-raspberry-lemonade", "dine_in/page_21.jpg", (0.38, 0.26, 0.62, 0.43), 20, True),
    ("bev-orange-soda", "dine_in/page_21.jpg", (0.70, 0.26, 0.94, 0.43), 20, True),
    ("bev-dirty-cola", "dine_in/page_21.jpg", (0.06, 0.60, 0.30, 0.76), 20, True),
    ("bev-iced-tea", "dine_in/page_21.jpg", (0.70, 0.60, 0.94, 0.76), 20, True),

    # --- DESSERTS: page_23 (3x2) ---
    ("dessert-dark-chocolate-mousse", "dine_in/page_23.jpg", (0.05, 0.28, 0.31, 0.42), 20, True),
    ("dessert-classic-cheesecake", "dine_in/page_23.jpg", (0.37, 0.28, 0.63, 0.42), 20, True),
    ("dessert-banoffee-pie", "dine_in/page_23.jpg", (0.69, 0.28, 0.95, 0.42), 20, True),
    ("dessert-lemon-ricotta-cake", "dine_in/page_23.jpg", (0.05, 0.63, 0.31, 0.75), 20, True),
    ("dessert-classic-tiramisu", "dine_in/page_23.jpg", (0.37, 0.63, 0.63, 0.75), 20, True),
    ("dessert-brownie", "dine_in/page_23.jpg", (0.69, 0.63, 0.95, 0.75), 20, True),

    # --- FOCACCIA SANDWICHES: promo_02.jpg (3x2) ---
    ("focaccia-halloumi-and-fig", "dine_in/promo_02.jpg", (0.04, 0.13, 0.32, 0.24), 20, True),
    ("focaccia-paneer-and-marinara", "dine_in/promo_02.jpg", (0.36, 0.13, 0.64, 0.24), 20, True),
    ("focaccia-smoked-chicken-roasted-pepper", "dine_in/promo_02.jpg", (0.68, 0.13, 0.96, 0.24), 20, True),
    ("focaccia-chicken-parmigiana", "dine_in/promo_02.jpg", (0.04, 0.47, 0.32, 0.58), 20, True),
    ("focaccia-sausage-and-mustard", "dine_in/promo_02.jpg", (0.36, 0.47, 0.64, 0.58), 20, True),
    ("focaccia-mortadella", "dine_in/promo_02.jpg", (0.68, 0.47, 0.96, 0.58), 20, True),

    # --- BREAKFAST TOASTIES: breakfast/page_02.png (3x3, center illustration) ---
    ("toastie-bread-and-butter", "breakfast/page_02.png", (0.04, 0.19, 0.32, 0.33), 18, True),
    ("toastie-burrata", "breakfast/page_02.png", (0.36, 0.19, 0.64, 0.32), 18, True),
    ("toastie-avocado", "breakfast/page_02.png", (0.68, 0.19, 0.96, 0.32), 18, True),
    ("toastie-wild-mushroom", "breakfast/page_02.png", (0.04, 0.46, 0.32, 0.57), 18, True),
    ("toastie-danish-blue", "breakfast/page_02.png", (0.68, 0.46, 0.96, 0.56), 18, True),
    ("toastie-wild-mushroom-soft-egg", "breakfast/page_02.png", (0.04, 0.72, 0.32, 0.85), 18, True),
    ("toastie-turkish", "breakfast/page_02.png", (0.36, 0.72, 0.64, 0.85), 18, True),
    ("toastie-smoked-beef", "breakfast/page_02.png", (0.68, 0.72, 0.96, 0.85), 18, True),
]


def trim_white(img: Image.Image, pad: int = 18, threshold: int = 247) -> Image.Image:
    rgb = img.convert("RGB")
    bg = Image.new("RGB", rgb.size, (255, 255, 255))
    diff = ImageChops.difference(rgb, bg)
    # Threshold faint shadow noise < (255-threshold)
    gray = diff.convert("L").point(lambda p: 255 if p > (255 - threshold) else 0)
    bbox = gray.getbbox()
    if bbox:
        l, t, r, b = bbox
        l = max(0, l - pad)
        t = max(0, t - pad)
        r = min(rgb.width, r + pad)
        b = min(rgb.height, b + pad)
        return rgb.crop((l, t, r, b))
    return rgb


def pad_to_square(img: Image.Image, size: int = 512) -> Image.Image:
    w, h = img.size
    side = max(w, h)
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(img, ((side - w) // 2, (side - h) // 2))
    return canvas.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cache: Dict[str, Image.Image] = {}
    records = []
    thumbs = []

    for slug, rel, (lf, tf, rf, bf), pad, make_sq in CROPS:
        src = MENU / rel
        if rel not in cache:
            cache[rel] = Image.open(src).convert("RGB")
        page = cache[rel]
        w, h = page.size
        crop = page.crop((int(w * lf), int(h * tf), int(w * rf), int(h * bf)))
        trimmed = trim_white(crop, pad=pad)
        final = pad_to_square(trimmed, 512) if make_sq else trimmed
        dest = OUT / f"{slug}.jpg"
        final.save(dest, "JPEG", quality=88, optimize=True)
        records.append({
            "slug": slug,
            "path": f"assets/dishes/{slug}.jpg",
            "source_page": f"assets/menu_pages/{rel}",
            "crop_box_norm": [lf, tf, rf, bf],
            "width": final.width,
            "height": final.height,
        })
        thumbs.append((slug, final.resize((160, 160), Image.LANCZOS)))

    # Write crop manifest
    (OUT / "_crop_manifest.json").write_text(json.dumps(records, indent=2), encoding="utf-8")

    # Build verification contact sheets (2 sheets of 40 so everything is easy to visually inspect)
    from PIL import ImageDraw
    cols, cell_w, cell_h = 8, 170, 188
    for sheet_idx in range(0, len(thumbs), 40):
        chunk = thumbs[sheet_idx : sheet_idx + 40]
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cell_w + 16, rows * cell_h + 16), (245, 243, 240))
        draw = ImageDraw.Draw(sheet)
        for i, (slug, th) in enumerate(chunk):
            r, c = divmod(i, cols)
            x, y = 8 + c * cell_w + 5, 8 + r * cell_h + 5
            sheet.paste(th, (x, y))
            label = slug.replace("pizza-", "").replace("dessert-", "").replace("focaccia-", "foc-").replace("toastie-", "tst-").replace("coffee-", "cof-").replace("bev-", "").replace("vegan-", "vg-")
            draw.text((x, y + 162), label[:20], fill=(35, 35, 35))
        sheet.save(ROOT / "assets" / f"_verify_crops_{sheet_idx // 40 + 1}.jpg", "JPEG", quality=85)

    print(f"Cropped {len(records)} individual dish photos -> {OUT}")


if __name__ == "__main__":
    main()
