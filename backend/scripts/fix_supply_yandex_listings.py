#!/usr/bin/env python3
"""Fix supply-checkout Yandex errors: name, price, publisher, pictures, link-free description."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent
_BACKEND = _SCRIPT.parent
_REPO = _BACKEND.parent
_SCRAPER = _REPO / "scripts" / "product_scraper"
_INDEX = _SCRAPER / "state" / "data" / "supply_checkout_test_paths.json"
_CONFIG = _SCRAPER / "config" / "supply_checkout_test_listings.json"
_REMAP_INDEX = _SCRAPER / "state" / "data" / "supply_checkout_mrkt_remap.json"
_PRODUCTS_ROOT_FILE = _REPO / ".products_root"

sys.path.insert(0, str(_BACKEND))
sys.path.insert(0, str(_SCRAPER))

from app.services.yandex_catalog_rules import (  # noqa: E402
    DEVELOPER_PARAM_ID,
    IMAGE_MIN_HEIGHT,
    IMAGE_MIN_WIDTH,
    PUBLISHER_RU_PARAM_ID,
    SERIES_PARAM_ID,
    image_meets_min_size,
    infer_digital_category,
)

# 45130897 is «Разработчик» (developer); «Издатель в России» is 45130831.
PUBLISHER_PARAM_ID = PUBLISHER_RU_PARAM_ID
# «Игровая серия» (not the brand — the brand/manufacturer belongs in offer.vendor).
BRAND_PARAM_ID = SERIES_PARAM_ID
DEFAULT_DIGITAL_CATEGORY_ID = 70301474
_BAD_NAME = re.compile(r"supply test|just a moment|vue\b|access denied", re.I)
_BAD_IMG_HOST = re.compile(
    r"numero\.wiki|cloudflare|challenge|pixel\.gif|1x1|tracking|badge\.svg",
    re.I,
)
_GOOD_IMG_HOST = re.compile(
    r"pinimg\.com|pinterest|steamstatic|akamai|wikimedia|epicgames|nintendo|playstation|"
    r"xboxservices|discordapp|googleusercontent|netflix|ikea|mmoga|static-assets",
    re.I,
)

# All Yandex offerIds from the supply-checkout push (incl. duplicates).
SUPPLY_OFFER_IDS = [
    "gameflip_d6846518_0404_4f55_9995_d7bb2800fdff",
    "g2a_try_to_get_europa_universalis_v_random_1",
    "gg_deals",
    "difmark_buy_cheap_apple_arcade_membership_3_mont",
    "royalcdkeys_among_us_steam_altergift",
    "driffle_capcut_pro_1_month_global_capcut_account",
    "cjs_cd_keys_zombie_driver_ultimate_edition_xbox_one",
    "startselect_73687",
    "seagm_google_play_gift_card_usd_5",
    "supply-test-nuuvem",
    "offgamers_netflix_gift_cards_offer_id_g17151427057",
    "recharge_google_play",
    "play_asia_70khhh",
    "mmoga_scum_html",
    "k4g_discord_nitro_trial_discord_global_3_mon",
    "loaded_injustice_gods_among_us_ultimate_edition",
    "hrk_steam_wallet_gift_card_5_gbp_europe",
    "kinguin_blade_ball_currency_global_tokens",
    "instant_gaming",
    "supply-test-driffle",
    "gamivo_steam_gift_card_1_usd",
    "electronic_first_call_of_duty_modern_warfare_ii_1_hour_2x",
    "eneba_nintendo_fortnite_wildcat_bundle_nintend",
    "hff1611steam",
    "supply-test-cdkeys",
]

# Minimal platform / genre template from a live game key (Activision COD row).
_PARAM_TEMPLATE = [
    {"parameterId": 45130450, "valueId": 50208421},
    {"parameterId": 45128695, "valueId": 50197066},
    {"parameterId": 45132091, "valueId": 50219212},
    {"parameterId": 37693330, "valueId": 39982970},
]


def _products_dir() -> Path:
    if _PRODUCTS_ROOT_FILE.is_file():
        line = _PRODUCTS_ROOT_FILE.read_text(encoding="utf-8").splitlines()[0].strip()
        if line:
            return Path(line).expanduser()
    return _REPO / "products"


def _infer_publisher(doc: dict) -> str:
    for key in ("publisher", "brand", "developer"):
        v = doc.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()[:80]
    name = (doc.get("name") or "").lower()
    vendor = (doc.get("source_store") or doc.get("catalog_source") or "").lower()
    rules = [
        ("google play", "Google"),
        ("netflix", "Netflix"),
        ("ikea", "IKEA"),
        ("steam", "Valve"),
        ("xbox", "Microsoft"),
        ("playstation", "Sony Interactive Entertainment"),
        ("nintendo", "Nintendo"),
        ("discord", "Discord"),
        ("capcut", "ByteDance"),
        ("call of duty", "Activision"),
        ("human fall flat", "No Brakes Games"),
        ("scum", "Gamepires"),
        ("elden", "Bandai Namco Entertainment"),
        ("minecraft", "Mojang Studios"),
        ("fortnite", "Epic Games"),
        ("roblox", "Roblox Corporation"),
        ("apple arcade", "Apple"),
        ("blade ball", "Roblox Corporation"),
    ]
    for needle, pub in rules:
        if needle in name:
            return pub
    if "ikea" in name:
        return "IKEA"
    if vendor:
        return doc.get("source_store") or doc.get("catalog_source") or "Digital Store"
    return "Digital Publisher"


def _infer_brand(doc: dict) -> str:
    name = (doc.get("name") or "").lower()
    rules = [
        ("call of duty", "Call of Duty"),
        ("europa universalis", "Europa Universalis"),
        ("human fall flat", "Human Fall Flat"),
        ("ori and the blind forest", "Ori"),
        ("injustice", "Injustice"),
        ("zombie driver", "Zombie Driver"),
        ("scum", "SCUM"),
        ("fortnite", "Fortnite"),
        ("discord nitro", "Discord"),
        ("capcut", "CapCut"),
        ("google play", "Google Play"),
        ("netflix", "Netflix"),
        ("ikea", "IKEA"),
        ("steam wallet", "Steam"),
        ("steam gift", "Steam"),
        ("apple arcade", "Apple"),
        ("blade ball", "Roblox"),
        ("transpawt", "Nintendo"),
    ]
    for needle, brand in rules:
        if needle in name:
            return brand
    pub = _infer_publisher(doc)
    return pub if pub != "Digital Publisher" else (doc.get("name") or "Digital")[:40]


def _config_for_sku(sku: str, cfg_by_store: dict) -> dict:
    low = sku.lower()
    for sid, row in cfg_by_store.items():
        key = sid.replace("_", "")
        if key in low or sid in low:
            return row
    if "g2a" in low or "gg_deals" in low:
        return cfg_by_store.get("g2a") or {}
    if "hff1611" in low or low == "instant_gaming":
        return cfg_by_store.get("instant_gaming") or {}
    if "royalcdkeys" in low or "loaded_injustice" in low:
        return cfg_by_store.get("loaded") or {}
    if "driffle" in low or "capcut" in low or low == "supply-test-driffle":
        return cfg_by_store.get("driffle") or {}
    if "cjs_cd" in low or "cdkeys" in low or "zombie_driver" in low or low == "supply-test-cdkeys":
        return cfg_by_store.get("cdkeys") or {}
    return {}


def _clean_display_name(name: str | None) -> str:
    n = (name or "").strip()
    n = re.sub(r"\s+", " ", n)
    if _BAD_NAME.search(n):
        return ""
    return n[:240]


def _chrome_page_html(page_url: str) -> str:
    if not page_url:
        return ""
    try:
        from headless import chrome_fetch

        return chrome_fetch(page_url, virtual_time_ms=22000, timeout=85) or ""
    except Exception:
        return ""


def _ensure_listing_urls(doc: dict, cfg_row: dict, listing_url: str) -> None:
    """Ensure source_url + purchase_links match supply-checkout config URLs."""
    cfg_row = cfg_row or {}
    url = (listing_url or cfg_row.get("url") or doc.get("source_url") or "").strip()
    if url:
        doc.setdefault("source_url", url)
    links = doc.get("purchase_links")
    if not isinstance(links, list):
        links = []
    seen = {
        (l.get("url") or "").split("#")[0].rstrip("/").lower()
        for l in links
        if isinstance(l, dict) and l.get("url")
    }
    for page_url in (url, cfg_row.get("url")):
        if not isinstance(page_url, str) or not page_url.startswith("http"):
            continue
        norm = page_url.split("#")[0].rstrip("/").lower()
        if norm in seen:
            continue
        seen.add(norm)
        links.insert(0, {"url": page_url, "store": cfg_row.get("store_id") or "supply"})
    if links:
        doc["purchase_links"] = links


def _dir_for_cfg(cfg_row: dict, index: dict, products_root: Path) -> Path | None:
    sid = (cfg_row or {}).get("store_id")
    if not sid or sid not in index:
        return None
    d = products_root / index[sid].replace("/", "\\")
    return d if d.is_dir() else None


def _merge_disk_doc(base: dict, product_dir: Path | None) -> dict:
    doc = dict(base)
    if not product_dir:
        return doc
    pf = product_dir / "product.json"
    if not pf.is_file():
        return doc
    try:
        disk = json.loads(pf.read_text(encoding="utf-8"))
    except Exception:
        return doc
    for key in (
        "purchase_links",
        "images",
        "source_url",
        "image_source_url",
        "eneba_url",
        "eneba_slug",
        "name",
    ):
        if disk.get(key):
            doc[key] = disk[key]
    yo = disk.get("yandex_offer") or {}
    if yo.get("pictures") and not doc.get("images"):
        doc["images"] = yo["pictures"]
    return doc


def _listing_image_urls(doc: dict, *, max_pages: int = 5) -> list[str]:
    """Images from product.json URLs (source + purchase_links), not blind search."""
    import scraper
    from catalog_media import gather_media_candidates

    def get_json(url: str, timeout: int = 45) -> dict:
        raw = scraper.http_get(url, timeout=timeout)
        return json.loads(raw.decode("utf-8", "ignore"))

    imgs, _videos = gather_media_candidates(
        doc,
        fetch_page=_chrome_page_html,
        get_json=get_json,
        extract_apollo=lambda _html: None,
        parse_product=lambda _apollo: None,
        fetch_html=_chrome_page_html,
        max_listing_pages=max_pages,
    )
    return imgs


def _download_cover_candidate(media: Path, img_url: str, *, trusted_listing: bool = False) -> str | None:
    import scraper
    from urllib.parse import urlparse

    if not img_url or _BAD_IMG_HOST.search(img_url) or len(img_url) > 800:
        return None
    host = urlparse(img_url).netloc
    if not trusted_listing:
        if not _GOOD_IMG_HOST.search(host) and not re.search(
            r"\.(jpg|jpeg|png|webp)(\?|$)", img_url, re.I
        ):
            return None
    for old in media.glob("cover*"):
        try:
            old.unlink()
        except Exception:
            pass
    from catalog_media import media_rel

    fn = scraper.download_image(img_url, media, "cover.jpg")
    if not fn:
        return None
    src = media / fn
    if not src.is_file() or src.stat().st_size < 2000:
        return None
    # Yandex rejects pictures smaller than 200x200 px on either side.
    if not image_meets_min_size(src.read_bytes()):
        print(f"  skip image smaller than {IMAGE_MIN_WIDTH}x{IMAGE_MIN_HEIGHT}: {img_url[:120]}")
        try:
            src.unlink()
        except Exception:
            pass
        return None
    return fn


def _fetch_cover_urls(
    doc: dict, product_dir: Path, *, cfg_row: dict | None = None, listing_url: str = ""
) -> list[str]:
    """Cover from listing pages linked in product.json (purchase_links / source_url)."""
    from urllib.parse import urlparse

    from app.config import settings
    from catalog_media import MEDIA_DIR_NAME, media_rel
    from media_enrich_search import bing_image_search, clean_search_title

    cfg_row = cfg_row or {}
    _ensure_listing_urls(doc, cfg_row, listing_url)
    media = product_dir / MEDIA_DIR_NAME
    media.mkdir(parents=True, exist_ok=True)

    candidates: list[str] = []
    if cfg_row.get("cover_image_url"):
        candidates.append(str(cfg_row["cover_image_url"]))

    for u in doc.get("image_source_url"), *(
        doc.get("images") or []
    ):
        if isinstance(u, str) and u.startswith("http") and u not in candidates:
            candidates.append(u)

    try:
        for u in _listing_image_urls(doc, max_pages=5):
            if u not in candidates:
                candidates.append(u)
    except Exception as exc:
        print(f"  listing images failed: {exc}")

    title = clean_search_title(doc)
    if not candidates:
        for q in (f"{title} cover art", f"{title} product image"):
            for img_url in bing_image_search(q, max_results=6):
                if img_url not in candidates:
                    candidates.append(img_url)
            if candidates:
                break

    cover_fn: str | None = None
    for i, img_url in enumerate(candidates):
        trusted = i < max(8, len(candidates))
        cover_fn = _download_cover_candidate(media, img_url, trusted_listing=trusted)
        if cover_fn:
            rel = media_rel(cover_fn if cover_fn.startswith("media/") else cover_fn)
            if not rel.startswith("media/"):
                rel = media_rel(cover_fn)
            doc["images"] = [rel]
            doc.setdefault("yandex_offer", {})["pictures"] = [rel]
            break

    base = (settings.PUBLIC_URL or "").rstrip("/")
    sku = (doc.get("yandex_offer") or {}).get("shopSku") or "item"
    hosted: list[str] = []
    if cover_fn and base and "localhost" not in base and "127.0.0.1" not in base:
        dest_root = _BACKEND / "media" / "supply_tests" / str(sku)
        dest_root.mkdir(parents=True, exist_ok=True)
        src = media / cover_fn
        if src.is_file():
            dest = dest_root / src.name
            dest.write_bytes(src.read_bytes())
            hosted.append(f"{base}/api/media/files/supply_tests/{sku}/{src.name}")
    if hosted:
        return hosted
    for img_url in candidates:
        if (
            img_url.startswith("https://")
            and len(img_url) <= 800
            and not _BAD_IMG_HOST.search(img_url)
            and (
                _GOOD_IMG_HOST.search(urlparse(img_url).netloc)
                or re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", img_url, re.I)
            )
        ):
            return [img_url]
    return []


def _parameter_values(doc: dict) -> list[dict]:
    from app.services.yandex_api import _with_email_digital_delivery

    pub = _infer_publisher(doc)
    dev = (doc.get("developer") or pub).strip() or pub
    params = [
        {"parameterId": DEVELOPER_PARAM_ID, "value": dev},
        {"parameterId": PUBLISHER_PARAM_ID, "value": pub},
    ]
    params.extend(dict(x) for x in _PARAM_TEMPLATE)
    return _with_email_digital_delivery(params)


def _remap_row_mrkt(row, db, business_id: int, *, remap: bool) -> str | None:
    """Assign MRKT-XXXXXXXX offer id. Returns previous offer id if changed."""
    if not remap:
        return None
    from app.services.mrkt_offer_id import allocate_mrkt_offer_id, is_mrkt_offer_id

    current = (row.yandex_market_sku or row.yandex_market_id or "").strip()
    if is_mrkt_offer_id(current):
        return None
    if not current:
        return None
    new_id = allocate_mrkt_offer_id(db, business_id)
    yfd = dict(row.yandex_full_data or {})
    yfd["offerId"] = new_id
    yfd["shopSku"] = new_id
    row.yandex_market_id = new_id
    row.yandex_market_sku = new_id
    row.yandex_full_data = yfd
    return current


def _sync_yandex_row(
    api,
    row,
    *,
    remap_from: str | None,
    name: str,
    desc: str,
    price_rub: float,
    pics: list[str],
    doc: dict,
) -> None:
    if remap_from:
        api.create_product(row)
        row.is_synced = True
        try:
            api.delete_product(remap_from)
            print(f"  Yandex removed legacy offer {remap_from}")
        except Exception as exc:
            print(f"  Yandex delete legacy {remap_from}: {exc}")
    else:
        _push_row_yandex(api, row, name=name, desc=desc, price_rub=price_rub, pics=pics, doc=doc)


def _push_row_yandex(api, row, *, name: str, desc: str, price_rub: float, pics: list[str], doc: dict) -> None:
    brand = doc.get("brand") or _infer_brand(doc)
    row.yandex_brand = brand
    doc["brand"] = brand
    api.update_product_name_description(row, name=name, description=desc)
    api.update_product_price(row.yandex_market_sku, price_rub)
    try:
        # Brand/manufacturer is offer.vendor; 45130731 is «Игровая серия».
        api.update_product_vendor(row, brand)
    except Exception as exc:
        print(f"  vendor update failed: {exc}")
    params = _parameter_values(doc)
    row.yandex_full_data = {
        **(row.yandex_full_data or {}),
        "parameterValues": params,
    }
    api.update_product_parameter_values(row, params)
    if pics:
        row.yandex_full_data = {**(row.yandex_full_data or {}), "pictures": pics}
        api.update_product_pictures(row, pics)
    category_id = int(
        getattr(row, "yandex_category_id", None)
        or doc.get("yandex_category_id")
        or DEFAULT_DIGITAL_CATEGORY_ID
    )
    api._update_offer_card_content(
        [
            {
                "offerId": row.yandex_market_sku,
                "categoryId": category_id,
                "parameterValues": params,
            }
        ]
    )
    api.update_product_stock(row.yandex_market_sku, 1)
    try:
        api.update_product_availability(row.yandex_market_sku, True)
    except Exception:
        pass
    # Keep the offer digital (downloadable + DBS) so orders come in as digital,
    # not courier. The email-delivery characteristic is already in `params`.
    try:
        api.set_offer_downloadable(row)
    except Exception as exc:
        print(f"  downloadable update failed: {exc}")


def _yandex_min_price(rub: float | None, *, floor: float = 49.0) -> float:
    v = float(rub or 0)
    if v < floor:
        return floor
    return v


def _collect_supply_skus(index: dict, products_root: Path) -> list[str]:
    skus = list(SUPPLY_OFFER_IDS)
    seen = set(skus)
    for sid, rel in index.items():
        pf = products_root / rel.replace("/", "\\") / "product.json"
        if not pf.is_file():
            continue
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        sku = (doc.get("yandex_offer") or {}).get("shopSku") or f"supply-test-{sid}"
        if sku not in seen:
            skus.append(sku)
            seen.add(sku)
    return skus


def _remap_supply_offers(db, store, business_id: int, skus: list[str], *, remap: bool, dry: bool) -> dict[str, str]:
    from app import models

    log: dict[str, str] = {}
    if not remap:
        return log
    for sku in skus:
        row = (
            db.query(models.Product)
            .filter(models.Product.store_id == store.id, models.Product.yandex_market_sku == sku)
            .first()
        )
        if not row:
            alt = (
                db.query(models.Product)
                .filter(models.Product.store_id == store.id, models.Product.yandex_market_id == sku)
                .first()
            )
            row = alt
        if not row:
            continue
        old = _remap_row_mrkt(row, db, business_id, remap=remap and not dry)
        if old:
            log[old] = row.yandex_market_sku or ""
            db.add(row)
            print(f"MRKT {old} -> {row.yandex_market_sku}")
    if log and not dry:
        prior = {}
        if _REMAP_INDEX.is_file():
            try:
                prior = json.loads(_REMAP_INDEX.read_text(encoding="utf-8"))
            except Exception:
                prior = {}
        prior.update(log)
        _REMAP_INDEX.parent.mkdir(parents=True, exist_ok=True)
        _REMAP_INDEX.write_text(json.dumps(prior, ensure_ascii=False, indent=2), encoding="utf-8")
    return log


def fix_catalog_docs(
    *,
    push: bool,
    store_id: int,
    dry: bool,
    remap_mrkt: bool,
    skip_images: bool = False,
    clear_images: bool = False,
) -> int:
    from app.database import SessionLocal
    from app import models
    from app.services.yandex_api import YandexMarketAPI
    from catalog_enrich import enrich_product_dict
    from yandex_buyer_text import apply_rich_listing_text, strip_urls_for_yandex

    if not _INDEX.is_file():
        print(f"Missing {_INDEX}")
        return 1

    index = json.loads(_INDEX.read_text(encoding="utf-8"))
    cfg_by_store = {}
    if _CONFIG.is_file():
        for row in json.loads(_CONFIG.read_text(encoding="utf-8")).get("listings") or []:
            cfg_by_store[row["store_id"]] = row

    products_root = _products_dir()
    db = SessionLocal()
    fixed = 0
    processed_skus: set[str] = set()
    try:
        store = db.query(models.MarketStore).filter(models.MarketStore.id == store_id).first()
        if not store:
            print(f"store_id {store_id} not found")
            return 1

        biz_row = (
            db.query(models.Product)
            .filter(models.Product.store_id == store.id)
            .order_by(models.Product.id.desc())
            .first()
        )
        business_id = biz_row.business_id if biz_row else store.owner_id
        supply_skus = _collect_supply_skus(index, products_root)
        _remap_supply_offers(
            db, store, business_id, supply_skus, remap=remap_mrkt, dry=dry
        )

        for sid, rel in sorted(index.items()):
            product_dir = products_root / rel.replace("/", "\\")
            pf = product_dir / "product.json"
            if not pf.is_file():
                print(f"SKIP missing {pf}")
                continue
            doc = json.loads(pf.read_text(encoding="utf-8"))
            cfg_row = cfg_by_store.get(sid) or {}
            if cfg_row.get("display_name"):
                name = str(cfg_row["display_name"]).strip()
            else:
                name = _clean_display_name(doc.get("name"))
            if not name:
                name = _clean_display_name((doc.get("yandex_offer") or {}).get("name"))
            if not name and sid in cfg_by_store:
                name = sid.replace("_", " ").title()
            doc["name"] = name or doc.get("name") or sid
            doc["publisher"] = _infer_publisher(doc)
            doc["yandex_category_id"] = doc.get("yandex_category_id") or infer_digital_category(
                doc.get("name"), doc.get("source_url"), doc.get("catalog_source")
            )
            enrich_product_dict(doc)
            apply_rich_listing_text(doc)
            listing_url = cfg_row.get("url") or doc.get("source_url") or ""
            pics = (
                []
                if dry
                else _fetch_cover_urls(doc, product_dir, cfg_row=cfg_row, listing_url=listing_url)
            )
            from crossref import to_rub

            price_rub = doc.get("yandex_selling_price_rub") or (
                ((doc.get("yandex_offer") or {}).get("price") or {}).get("value")
            )
            if doc.get("source_price_native") and doc.get("source_currency"):
                price_rub = to_rub(doc["source_price_native"], doc["source_currency"]) or price_rub
            for link in doc.get("purchase_links") or []:
                if isinstance(link, dict) and link.get("price_rub"):
                    price_rub = link["price_rub"]
                    break
            price_rub = _yandex_min_price(price_rub)
            doc["yandex_selling_price_rub"] = price_rub
            yo = doc.setdefault("yandex_offer", {})
            yo["name"] = doc["name"]
            yo["description"] = doc.get("yandex_market_description") or strip_urls_for_yandex(
                yo.get("description") or ""
            )
            yo["price"] = {"value": price_rub, "currencyId": "RUR"}
            if pics:
                yo["pictures"] = pics
            yo["parameterValues"] = _parameter_values(doc)
            doc.pop("supply_checkout_test", None)

            sku = yo.get("shopSku") or f"supply-test-{sid}"
            row = (
                db.query(models.Product)
                .filter(models.Product.store_id == store.id, models.Product.yandex_market_sku == sku)
                .first()
            )
            if row and row.yandex_market_sku:
                yo["shopSku"] = row.yandex_market_sku
                sku = row.yandex_market_sku
                yo.setdefault("offerId", sku)
            if not dry:
                pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            if not row:
                # fallback: fuzzy match by store slice in sku
                row = (
                    db.query(models.Product)
                    .filter(
                        models.Product.store_id == store.id,
                        models.Product.yandex_market_sku.ilike(f"%{sid.replace('_', '')[:8]}%"),
                    )
                    .order_by(models.Product.id.desc())
                    .first()
                )

            desc = yo["description"]
            print(f"FIX {sid}: {doc['name'][:60]} | ₽{price_rub} | pics {len(pics)}")

            if dry or not row:
                if not row:
                    print(f"  (no DB row for sku {sku})")
                continue

            row.name = doc["name"]
            row.description = desc
            row.selling_price = price_rub
            row.cost_price = max(price_rub * 0.65, 10)
            row.yandex_category_id = DEFAULT_DIGITAL_CATEGORY_ID
            yfd = dict(row.yandex_full_data or {})
            yfd.update(
                {
                    "offerId": row.yandex_market_sku,
                    "shopSku": row.yandex_market_sku,
                    "name": doc["name"],
                    "description": desc,
                    "basicPrice": {"value": price_rub, "currencyId": "RUR"},
                    "marketCategoryId": DEFAULT_DIGITAL_CATEGORY_ID,
                    "pictures": pics,
                    "parameterValues": _parameter_values(doc),
                    "downloadable": True,
                    "model": "DBS",
                    "vat": "NOT_APPLICABLE",
                }
            )
            row.yandex_full_data = yfd
            row.supply_offers = doc.get("purchase_links") or row.supply_offers
            row.yandex_brand = _infer_brand(doc)
            doc["brand"] = row.yandex_brand
            db.add(row)
            fixed += 1
            cur_sku = row.yandex_market_sku or sku
            processed_skus.add(cur_sku)
            remap_from = None
            if remap_mrkt and not dry:
                remap_from = _remap_row_mrkt(row, db, business_id, remap=True)
                if remap_from:
                    cur_sku = row.yandex_market_sku or cur_sku
                    processed_skus.add(cur_sku)
                    yo["shopSku"] = cur_sku
                    doc.setdefault("yandex_offer", {})["shopSku"] = cur_sku
                    pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

            if push:
                api = YandexMarketAPI(business_id=row.business_id, db=db, store_id=store.id)
                try:
                    _sync_yandex_row(
                        api,
                        row,
                        remap_from=remap_from,
                        name=row.name,
                        desc=desc,
                        price_rub=price_rub,
                        pics=pics,
                        doc=doc,
                    )
                    print(f"  Yandex updated {row.yandex_market_sku}")
                except Exception as exc:
                    print(f"  Yandex FAIL {row.yandex_market_sku}: {exc}")

        # Also fix duplicate / leftover rows still named Supply test
        extra = (
            db.query(models.Product)
            .filter(
                models.Product.store_id == store.id,
                models.Product.name.ilike("%supply test%"),
            )
            .all()
        )
        for row in extra:
            sku = row.yandex_market_sku or ""
            if sku in processed_skus:
                continue
            if _BAD_NAME.search(row.name or ""):
                new_name = (row.description or sku).split("\n")[0][:120]
                if _BAD_NAME.search(new_name):
                    new_name = sku.replace("_", " ").replace("-", " ")[:120]
                row.name = new_name
            desc = strip_urls_for_yandex(row.description or "")
            row.description = desc
            price_rub = _yandex_min_price(row.selling_price)
            row.selling_price = price_rub
            yfd = dict(row.yandex_full_data or {})
            yfd["description"] = desc
            yfd["name"] = row.name
            yfd["basicPrice"] = {"value": price_rub, "currencyId": "RUR"}
            yfd.setdefault("parameterValues", [])
            pubs = [p for p in yfd["parameterValues"] if p.get("parameterId") == PUBLISHER_PARAM_ID]
            doc_extra = {"name": row.name, "brand": _infer_brand({"name": row.name})}
            params_extra = _parameter_values(doc_extra)
            yfd["parameterValues"] = params_extra
            row.yandex_brand = doc_extra["brand"]
            row.yandex_full_data = yfd
            db.add(row)
            fixed += 1
            if push and row.yandex_market_sku:
                api = YandexMarketAPI(business_id=row.business_id, db=db, store_id=store.id)
                try:
                    api.update_product_name_description(
                        row, name=row.name, description=row.description or ""
                    )
                    api.update_product_price(row.yandex_market_sku, price_rub)
                    api.update_product_parameter_values(row, params_extra)
                    api._update_offer_card_content(
                        [
                            {
                                "offerId": row.yandex_market_sku,
                                "categoryId": DEFAULT_DIGITAL_CATEGORY_ID,
                                "parameterValues": params_extra,
                            }
                        ]
                    )
                    print(f"  Yandex extra {row.yandex_market_sku}")
                except Exception as exc:
                    print(f"  Yandex extra FAIL: {exc}")

        # Second pass: every known supply offerId (duplicates / renames / hidden).
        api_global = None
        if push and store:
            biz_row = (
                db.query(models.Product)
                .filter(models.Product.store_id == store.id)
                .order_by(models.Product.id.desc())
                .first()
            )
            if biz_row and biz_row.business_id:
                api_global = YandexMarketAPI(
                    business_id=biz_row.business_id, db=db, store_id=store.id
                )
        active_offer_ids = []
        for oid in SUPPLY_OFFER_IDS:
            row_probe = (
                db.query(models.Product)
                .filter(
                    models.Product.store_id == store.id,
                    (
                        (models.Product.yandex_market_sku == oid)
                        | (models.Product.yandex_market_id == oid)
                    ),
                )
                .first()
            )
            active_offer_ids.append(row_probe.yandex_market_sku if row_probe else oid)

        for offer_id in active_offer_ids:
            if offer_id in processed_skus:
                continue
            row = (
                db.query(models.Product)
                .filter(
                    models.Product.store_id == store.id,
                    models.Product.yandex_market_sku == offer_id,
                )
                .first()
            )
            if not row:
                print(f"SKIP offer not in DB: {offer_id}")
                continue
            cfg_row = _config_for_sku(offer_id, cfg_by_store)
            name = str(cfg_row.get("display_name") or row.name or offer_id).strip()
            if _BAD_NAME.search(name):
                name = str(cfg_row.get("display_name") or offer_id.replace("_", " "))[:240]
            doc = {
                "name": name,
                "source_url": cfg_row.get("url") or "",
                "yandex_offer": {"shopSku": offer_id},
            }
            doc["publisher"] = _infer_publisher(doc)
            doc["brand"] = _infer_brand(doc)
            apply_rich_listing_text(doc)
            desc = doc.get("yandex_market_description") or strip_urls_for_yandex(row.description or "")
            from crossref import to_rub

            price_rub = _yandex_min_price(row.selling_price)
            if cfg_row.get("supply_choice"):
                sc = cfg_row["supply_choice"]
                pr = to_rub(sc.get("amount"), sc.get("currency"))
                if pr:
                    price_rub = _yandex_min_price(pr)
            tmp_dir = products_root / "_repair_tmp" / offer_id
            tmp_dir.mkdir(parents=True, exist_ok=True)
            pics = [] if dry else _fetch_cover_urls(
                doc, tmp_dir, cfg_row=cfg_row, listing_url=cfg_row.get("url") or ""
            )
            row.name = name
            row.description = desc
            row.selling_price = price_rub
            row.yandex_brand = doc["brand"]
            row.yandex_category_id = DEFAULT_DIGITAL_CATEGORY_ID
            yfd = dict(row.yandex_full_data or {})
            yfd.update(
                {
                    "offerId": offer_id,
                    "shopSku": offer_id,
                    "name": name,
                    "description": desc,
                    "basicPrice": {"value": price_rub, "currencyId": "RUR"},
                    "marketCategoryId": DEFAULT_DIGITAL_CATEGORY_ID,
                    "pictures": pics,
                    "parameterValues": _parameter_values(doc),
                    "vat": "NOT_APPLICABLE",
                    "downloadable": True,
                    "model": "DBS",
                }
            )
            row.yandex_full_data = yfd
            db.add(row)
            fixed += 1
            remap_from = None
            if remap_mrkt and not dry:
                remap_from = _remap_row_mrkt(row, db, business_id, remap=True)
            cur = row.yandex_market_sku or offer_id
            processed_skus.add(cur)
            print(f"REPAIR {cur}: {name[:55]} | ₽{price_rub} | pics {len(pics)}")
            if push and api_global:
                try:
                    _sync_yandex_row(
                        api_global,
                        row,
                        remap_from=remap_from,
                        name=name,
                        desc=desc,
                        price_rub=price_rub,
                        pics=pics,
                        doc=doc,
                    )
                    print(f"  Yandex repaired {cur}")
                except Exception as exc:
                    print(f"  Yandex repair FAIL {cur}: {exc}")

        if push and api_global:
            for offer_id in active_offer_ids:
                try:
                    api_global.update_product_stock(offer_id, 1)
                except Exception as exc:
                    print(f"  stock FAIL {offer_id}: {exc}")

        if not dry:
            db.commit()
        print(f"Done. Touched {fixed} DB row(s).")
        return 0
    finally:
        db.close()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--push-yandex", action="store_true")
    p.add_argument("--store-id", type=int, default=1)
    p.add_argument(
        "--remap-mrkt",
        action="store_true",
        help="Replace long supply slugs with MRKT-XXXXXXXX article numbers on DB + Yandex",
    )
    args = p.parse_args()
    if args.push_yandex and not args.apply:
        print("--push-yandex requires --apply")
        return 2
    return fix_catalog_docs(
        push=args.push_yandex,
        store_id=args.store_id,
        dry=not args.apply,
        remap_mrkt=args.remap_mrkt,
    )


if __name__ == "__main__":
    raise SystemExit(main())