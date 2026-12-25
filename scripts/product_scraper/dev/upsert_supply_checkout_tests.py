"""Create/update supply checkout test products on disk from config/supply_checkout_test_listings.json."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import scraper  # noqa: E402
from catalog_enrich import enrich_product_dict  # noqa: E402
from catalog_identity import norm_source_url  # noqa: E402
from catalog_media import MEDIA_DIR_NAME, media_rel  # noqa: E402
from catalog_save import save_shop_listing  # noqa: E402
from crossref import to_rub  # noqa: E402
from paths import DATA_DIR, DIGITAL_CATALOG_DIR, ensure_layout, iter_product_json_files  # noqa: E402
from purchasable_amount import (  # noqa: E402
    attach_to_purchase_link,
    build_purchasable_amount,
    detect_from_html,
    merge_supply_choice,
    yandex_group_block,
)
from sources.generic_shop import _guess_price_currency, _guess_preorder  # noqa: E402

CONFIG = ROOT / "config" / "supply_checkout_test_listings.json"
INDEX_PATH = DATA_DIR / "supply_checkout_test_paths.json"
TEST_ROOT = DIGITAL_CATALOG_DIR / "_supply_checkout_tests"


def _norm_url(url: str) -> str:
    return norm_source_url(url)


def _find_by_url(url: str, *, full_scan: bool = False) -> Path | None:
    n = _norm_url(url)
    if TEST_ROOT.is_dir():
        for pf in TEST_ROOT.rglob("product.json"):
            try:
                doc = json.loads(pf.read_text(encoding="utf-8"))
            except Exception:
                continue
            if _norm_url(doc.get("source_url") or "") == n:
                return pf.parent
    if not full_scan:
        return None
    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if _norm_url(doc.get("source_url") or "") == n:
            return pf.parent
        for link in doc.get("purchase_links") or []:
            if isinstance(link, dict) and _norm_url(link.get("url") or "") == n:
                return pf.parent
    return None


def _title_from_html(html: str) -> str:
    m = re.search(r"<title[^>]*>([^<]+)</title>", html or "", re.I)
    return scraper.strip_suffix((m.group(1) if m else "Supply test").strip(), [])


def _fetch_html(url: str) -> str:
    try:
        from headless import chrome_fetch

        return chrome_fetch(url, virtual_time_ms=22000, timeout=90) or ""
    except Exception:
        return ""


def _ensure_product_dir(
    entry: dict, ctx_keys: dict, seen_urls: set[str], *, skip_fetch: bool = False
) -> Path:
    url = entry["url"]
    store_id = entry["store_id"]
    label = entry.get("label") or store_id
    existing = _find_by_url(url, full_scan=False)
    if existing is None:
        idx = {}
        if INDEX_PATH.is_file():
            idx = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
        rel = idx.get(store_id)
        if rel:
            candidate = DIGITAL_CATALOG_DIR.parent / rel
            if candidate.is_dir() and (candidate / "product.json").is_file():
                existing = candidate

    html = "" if skip_fetch else _fetch_html(url)
    title = _title_from_html(html) if html else f"Supply test {store_id}"
    price, currency = _guess_price_currency(html)
    if price is None:
        sc = entry.get("supply_choice") or {}
        price = float(sc.get("amount") or 9.99)
        currency = sc.get("currency") or "EUR"
    is_po, status = _guess_preorder(html, title)
    desc = ""
    dm = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', html, re.I)
    if dm:
        desc = dm.group(1)

    if existing is None:
        TEST_ROOT.mkdir(parents=True, exist_ok=True)
        dest = save_shop_listing(
            label,
            title,
            url,
            price,
            currency,
            ctx_keys,
            seen_urls,
            description=desc,
            is_preorder=is_po,
            status_label=status,
            site_id=store_id,
            harvest_listing_id=url,
        )
        if dest is None:
            slug = scraper.folder_safe(f"{store_id}_test", 50)
            dest = TEST_ROOT / slug
            dest.mkdir(parents=True, exist_ok=True)
        existing = dest

    pf = existing / "product.json"
    if pf.is_file():
        doc = json.loads(pf.read_text(encoding="utf-8"))
    else:
        doc = {}

    doc["source_url"] = url
    doc["source_store"] = label
    doc["catalog_source"] = label
    doc["harvest_site_id"] = store_id
    doc["supply_checkout_test"] = True
    doc["supply_test_store"] = store_id
    if title:
        doc["name"] = title[:240]

    detected = detect_from_html(html, url)
    choice = entry.get("supply_choice")
    if choice:
        doc["purchasable_amount"] = detected or build_purchasable_amount(
            currency=choice.get("currency") or "EUR"
        )
        merge_supply_choice(doc, choice)
    elif detected:
        doc["purchasable_amount"] = detected

    gkey = entry.get("yandex_group_key")
    if gkey:
        doc["yandex_listing_group"] = yandex_group_block(gkey, doc)

    enrich_product_dict(doc, extra_description=desc)

    link = {
        "store": store_id,
        "name": doc.get("name"),
        "url": url,
        "price_native": price,
        "currency": (currency or "EUR").upper(),
        "price_rub": to_rub(price, currency),
        "price_basis": "supply_checkout_test",
    }
    attach_to_purchase_link(link, doc)
    doc["purchase_links"] = [link]
    doc.setdefault("fulfillment", "digital_key")
    doc["fulfillment_mode_hint"] = "supply_auto"

    yo = doc.setdefault("yandex_offer", {})
    slug = f"supply-test-{store_id}"
    existing_sku = (yo.get("shopSku") or "").strip()
    if existing_sku.upper().startswith("MRKT-"):
        pass
    else:
        yo["shopSku"] = existing_sku or slug
    yo["name"] = doc.get("name") or slug
    yo["vendor"] = label
    # prices from catalog if missing
    if doc.get("yandex_selling_price_rub"):
        yo.setdefault("price", {"value": doc["yandex_selling_price_rub"], "currencyId": "RUR"})

    media = existing / MEDIA_DIR_NAME
    media.mkdir(parents=True, exist_ok=True)
    if html and not doc.get("images"):
        from catalog_media import _OG_IMAGE_RE

        m = _OG_IMAGE_RE.search(html)
        if m:
            fn = scraper.download_image(m.group(1), media, "cover.jpg")
            if fn:
                rel = media_rel(fn)
                doc["images"] = [rel]
                yo["pictures"] = [rel]

    pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return existing


def main() -> int:
    ensure_layout()
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(CONFIG))
    parser.add_argument("--enrich-media", action="store_true", help="Run enrich_product_media on touched rows")
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Do not call headless Chrome (fast path; no og:image)",
    )
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    listings = cfg.get("listings") or []
    ctx_keys: dict = {}
    seen_urls: set[str] = set()
    index: dict[str, str] = {}

    for entry in listings:
        dest = _ensure_product_dir(entry, ctx_keys, seen_urls, skip_fetch=args.skip_fetch)
        rel = dest.relative_to(DIGITAL_CATALOG_DIR.parent)
        index[entry["store_id"]] = str(rel).replace("\\", "/")
        print(f"OK {entry['store_id']}: {dest}")

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(index, indent=2), encoding="utf-8")
    print(f"Wrote index -> {INDEX_PATH}")

    if args.enrich_media:
        import enrich_product_media as epm

        for store_id, rel in index.items():
            product_dir = DIGITAL_CATALOG_DIR.parent / rel
            epm.enrich_one(product_dir)
            print(f"media enriched {store_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())