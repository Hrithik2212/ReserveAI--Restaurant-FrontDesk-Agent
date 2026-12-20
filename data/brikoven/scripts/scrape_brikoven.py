"""Scrape public Brik Oven brand, menu, and photography assets from brikoven.com.

Outputs neatly organized files under data/brikoven/assets/ plus scrape_manifest.json.
Uses Python stdlib + Pillow (for optional resize/optimization).
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import ssl
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

BASE_URL = "https://www.brikoven.com"
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

CTX = ssl.create_default_context()

MAX_MENU_WIDTH = 1600
MAX_GALLERY_WIDTH = 1200
MAX_BRAND_WIDTH = 1600


def fetch_bytes(url: str, timeout: int = 30) -> bytes:
    if url.startswith("//"):
        url = "https:" + url
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as resp:
        return resp.read()


def fetch_text(path: str) -> str:
    return fetch_bytes(BASE_URL + path).decode("utf-8", errors="replace")


def normalize_sqsp_url(url: str) -> str:
    if url.startswith("//"):
        url = "https:" + url
    url = url.replace("&amp;", "&")
    # Strip ?format=... so we get the clean original image
    return re.sub(r"\?format=.*$", "", url)


def extract_img_urls(html: str) -> List[Tuple[str, str]]:
    """Return ordered unique (url, alt) tuples from <img> tags."""
    out: List[Tuple[str, str]] = []
    seen = set()
    for m in re.finditer(r"<img\b[^>]*>", html, flags=re.IGNORECASE):
        tag = m.group(0)
        src = ""
        for attr in ("data-src", "src"):
            sm = re.search(rf'\b{attr}="([^"]+)"', tag, flags=re.IGNORECASE)
            if sm and not sm.group(1).startswith("data:"):
                src = sm.group(1)
                break
        if not src:
            continue
        norm = normalize_sqsp_url(src)
        if "squarespace-cdn.com" not in norm and "static1.squarespace.com" not in norm:
            continue
        if norm in seen:
            continue
        seen.add(norm)
        am = re.search(r'\balt="([^"]*)"', tag, flags=re.IGNORECASE)
        alt = am.group(1).strip() if am else ""
        out.append((norm, alt))
    return out


def optimize_and_save(raw: bytes, dest: Path, max_width: int) -> Dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    ext = dest.suffix.lower()
    if ext == ".ico":
        dest.write_bytes(raw)
        return {"bytes": len(raw), "width": None, "height": None}
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(raw))
        orig_w, orig_h = img.size
        if max_width and orig_w > max_width:
            ratio = max_width / orig_w
            img = img.resize((max_width, max(1, int(orig_h * ratio))), Image.LANCZOS)
        fmt = img.format or ("PNG" if ext == ".png" else "JPEG")
        save_kwargs = {}
        if ext in (".jpg", ".jpeg"):
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGB")
            fmt = "JPEG"
            save_kwargs = {"quality": 86, "optimize": True}
        elif ext == ".png":
            fmt = "PNG"
            save_kwargs = {"optimize": True}
        elif ext == ".webp":
            fmt = "WEBP"
            save_kwargs = {"quality": 86}
        buf = io.BytesIO()
        img.save(buf, format=fmt, **save_kwargs)
        data = buf.getvalue()
        dest.write_bytes(data)
        return {
            "bytes": len(data),
            "orig_bytes": len(raw),
            "width": img.size[0],
            "height": img.size[1],
            "orig_width": orig_w,
            "orig_height": orig_h,
        }
    except Exception as exc:
        dest.write_bytes(raw)
        return {"bytes": len(raw), "width": None, "height": None, "note": f"raw_saved: {exc}"}


def slugify_filename(url: str, fallback: str) -> str:
    tail = url.rsplit("/", 1)[-1].split("?")[0]
    tail = urllib.parse.unquote(tail) if hasattr(urllib, "parse") else tail
    stem, _, ext = tail.rpartition(".")
    if not stem:
        stem, ext = fallback, "jpg"
    stem = re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()
    ext = re.sub(r"[^a-zA-Z0-9]+", "", ext).lower() or "jpg"
    return f"{stem}.{ext}"


def main() -> None:
    import urllib.parse  # noqa: F401

    manifest = {
        "source": BASE_URL,
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "assets": [],
        "pages_fetched": {},
    }

    def record(category: str, url: str, dest: Path, alt: str = "", extra: Dict | None = None) -> None:
        rel = dest.relative_to(ROOT).as_posix()
        entry = {"category": category, "path": rel, "source_url": url, "alt": alt}
        if extra:
            entry.update(extra)
        manifest["assets"].append(entry)

    # 1. Fetch key pages
    page_paths = [
        "/",
        "/reservation",
        "/menue",
        "/breakfastmenu",
        "/deli",
        "/catering",
        "/gallery",
        "/wine-menu-indiranagar",
        "/sundaybrunch",
        "/experiences",
        "/features1",
        "/stores-direction-info-copy",
    ]
    pages: Dict[str, str] = {}
    for p in page_paths:
        print(f"Fetching {p}...")
        try:
            html = fetch_text(p)
            pages[p] = html
            manifest["pages_fetched"][p] = {"ok": True, "length": len(html)}
        except Exception as exc:
            print(f"  ERROR fetching {p}: {exc}")
            manifest["pages_fetched"][p] = {"ok": False, "error": str(exc)}

    # 2. Brand assets (logo, stamp icon, favicon)
    brand_urls = [
        (
            "https://images.squarespace-cdn.com/content/v1/5c2735a6710699da341b3996/fbcd51dc-f1b6-4c48-9421-4c614383f543/logo.png",
            ASSETS / "brand" / "logo.png",
            "Brik Oven Wordmark Logo",
        ),
        (
            "https://static1.squarespace.com/static/5c2735a6710699da341b3996/t/5e438663e18410652615f934/1581483620447/LOGO+Icon-01.png?format=1500w",
            ASSETS / "brand" / "icon_stamp.png",
            "Brik Oven Stamp Icon",
        ),
        (
            "https://images.squarespace-cdn.com/content/v1/5c2735a6710699da341b3996/a2fe39d6-e643-4907-9285-4216e595446d/favicon.ico",
            ASSETS / "brand" / "favicon.ico",
            "Brik Oven Favicon",
        ),
    ]
    for url, dest, alt in brand_urls:
        try:
            raw = fetch_bytes(url)
            meta = optimize_and_save(raw, dest, MAX_BRAND_WIDTH)
            record("brand", url, dest, alt, meta)
            print(f"  Saved {dest.relative_to(ROOT)} ({meta.get('width')}x{meta.get('height')}, {meta['bytes']}B)")
        except Exception as exc:
            print(f"  ERROR downloading brand {url}: {exc}")

    # 3. Decode inline base64 images from /reservation (hero pizza, offer cards, posters)
    res_html = pages.get("/reservation", "")
    if res_html:
        b64_matches = list(re.finditer(r'data:image/([a-zA-Z0-9+]+);base64,([A-Za-z0-9+/=]+)', res_html))
        seen_hashes = set()
        idx = 0
        for m in b64_matches:
            mime_sub = m.group(1).lower()
            ext = {"jpeg": "jpg", "svg+xml": "svg"}.get(mime_sub, mime_sub)
            data_str = m.group(2)
            # Capture nearby id/class/alt context for identification
            start = max(0, m.start() - 220)
            ctx_snip = re.sub(r"\s+", " ", res_html[start : m.start()]).strip()
            try:
                raw = base64.b64decode(data_str)
            except Exception:
                continue
            if len(raw) < 1500:  # skip tiny decorative icons/spacers
                continue
            h = hashlib.sha256(raw).hexdigest()[:12]
            if h in seen_hashes:
                continue
            seen_hashes.add(h)
            idx += 1
            dest = ASSETS / "brand" / f"reservation_{idx:02d}.{ext}"
            if ext == "svg":
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
                meta = {"bytes": len(raw), "width": None, "height": None}
            else:
                meta = optimize_and_save(raw, dest, MAX_BRAND_WIDTH)
            alt_m = re.search(r'alt="([^"]*)"', ctx_snip)
            cls_m = re.search(r'class="([^"]*)"', ctx_snip)
            alt = alt_m.group(1) if alt_m else (cls_m.group(1) if cls_m else "")
            record("brand_embedded", f"{BASE_URL}/reservation#embedded-{idx:02d}", dest, alt, {**meta, "sha": h})
            print(f"  Decoded {dest.relative_to(ROOT)} ({meta.get('width')}x{meta.get('height')}, {meta['bytes']}B)")

    # 4. Dine-in menu pages (/menue)
    menu_html = pages.get("/menue", "")
    menu_imgs = extract_img_urls(menu_html)
    # Sort menu pages numerically (Page_01 .. Page_24) and keep Group_559 / Group_560 promos separate
    numbered = []
    promos = []
    for url, alt in menu_imgs:
        if "logo.png" in url.lower():
            continue
        pm = re.search(r"Page_(\d+)", url, flags=re.IGNORECASE)
        if pm:
            numbered.append((int(pm.group(1)), url, alt))
        else:
            promos.append((url, alt))
    numbered.sort(key=lambda t: t[0])
    for num, url, alt in numbered:
        dest = ASSETS / "menu_pages" / "dine_in" / f"page_{num:02d}.jpg"
        try:
            raw = fetch_bytes(url)
            meta = optimize_and_save(raw, dest, MAX_MENU_WIDTH)
            record("menu_dine_in", url, dest, alt, {"page_number": num, **meta})
            print(f"  Saved {dest.relative_to(ROOT)} ({meta.get('width')}x{meta.get('height')})")
        except Exception as exc:
            print(f"  ERROR dine-in page {num}: {exc}")
    for i, (url, alt) in enumerate(promos, 1):
        fname = urllib.parse.unquote(url.rsplit("/", 1)[-1]).lower()
        ext = fname.rsplit(".", 1)[-1] if "." in fname else "jpg"
        dest = ASSETS / "menu_pages" / "dine_in" / f"promo_{i:02d}.{ext}"
        try:
            raw = fetch_bytes(url)
            meta = optimize_and_save(raw, dest, MAX_MENU_WIDTH)
            record("menu_promo", url, dest, alt, meta)
            print(f"  Saved {dest.relative_to(ROOT)} ({meta.get('width')}x{meta.get('height')})")
        except Exception as exc:
            print(f"  ERROR promo {i}: {exc}")

    # 5. Breakfast menu pages (/breakfastmenu)
    bf_imgs = [(u, a) for u, a in extract_img_urls(pages.get("/breakfastmenu", "")) if "logo.png" not in u.lower()]
    for i, (url, alt) in enumerate(bf_imgs, 1):
        ext = "png" if url.lower().endswith(".png") else "jpg"
        dest = ASSETS / "menu_pages" / "breakfast" / f"page_{i:02d}.{ext}"
        try:
            raw = fetch_bytes(url)
            meta = optimize_and_save(raw, dest, MAX_MENU_WIDTH)
            record("menu_breakfast", url, dest, alt, {"page_number": i, **meta})
            print(f"  Saved {dest.relative_to(ROOT)} ({meta.get('width')}x{meta.get('height')})")
        except Exception as exc:
            print(f"  ERROR breakfast page {i}: {exc}")

    # 6. Wine menu (/wine-menu-indiranagar)
    wine_imgs = [(u, a) for u, a in extract_img_urls(pages.get("/wine-menu-indiranagar", "")) if "logo.png" not in u.lower()]
    for i, (url, alt) in enumerate(wine_imgs, 1):
        ext = "png" if url.lower().endswith(".png") else "jpg"
        dest = ASSETS / "menu_pages" / "wine" / f"wine_{i:02d}.{ext}"
        try:
            raw = fetch_bytes(url)
            meta = optimize_and_save(raw, dest, MAX_MENU_WIDTH)
            record("menu_wine", url, dest, alt, {"page_number": i, **meta})
            print(f"  Saved {dest.relative_to(ROOT)} ({meta.get('width')}x{meta.get('height')})")
        except Exception as exc:
            print(f"  ERROR wine page {i}: {exc}")

    # 7. Gallery, home, deli, catering, brunch, experiences photography
    gallery_sources = [
        ("home", "/"),
        ("deli", "/deli"),
        ("catering", "/catering"),
        ("gallery", "/gallery"),
        ("brunch", "/sundaybrunch"),
        ("experiences", "/experiences"),
    ]
    seen_gallery = set()
    for prefix, path in gallery_sources:
        html = pages.get(path, "")
        for i, (url, alt) in enumerate(extract_img_urls(html), 1):
            if "logo.png" in url.lower() or "favicon" in url.lower():
                continue
            if url in seen_gallery:
                continue
            seen_gallery.add(url)
            fname = slugify_filename(url, f"{prefix}_{i:02d}")
            dest = ASSETS / "gallery" / f"{prefix}_{i:02d}_{fname}"
            try:
                raw = fetch_bytes(url)
                meta = optimize_and_save(raw, dest, MAX_GALLERY_WIDTH)
                record(f"gallery_{prefix}", url, dest, alt, meta)
                print(f"  Saved {dest.relative_to(ROOT)} ({meta.get('width')}x{meta.get('height')})")
            except Exception as exc:
                print(f"  ERROR gallery {prefix} {url}: {exc}")

    # Save manifest
    manifest_path = ROOT / "scrape_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nDONE! Saved {len(manifest['assets'])} assets. Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
