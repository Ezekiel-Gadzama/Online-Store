"""Save discovered catalog items (games, subscriptions, marketplace listings)."""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

import scraper
from catalog_media import MEDIA_DIR_NAME, media_rel
from paths import catalog_dir
from store_discover import is_blocked_name, load_catalog_games, norm_game

if TYPE_CHECKING:
    from collect.filters import CollectFilters


def infer_fulfillment(name, url=""):
    blob = f"{name} {url}".lower()
    if any(
        x in blob
        for x in (
            "perpetual", "бессрочн", "not a key", "not key", "lifetime",
            "без подписк", "no subscription",
        )
    ):
        return "perpetual_license"
    if any(x in blob for x in ("account", "login", "subscription", "membership", "renew", "подписк")):
        return "account_or_subscription"
    if any(x in blob for x in ("gift card", "gift-card", "voucher", "top up", "top-up")):
        return "gift_card"
    return "digital_key"


def infer_product_type(name, fulfillment, store=""):
    blob = f"{name} {store}".lower()
    if fulfillment in ("account_or_subscription",) or "subscription" in blob or "подписк" in blob:
        return "subscription"
    if fulfillment == "perpetual_license" or any(
        x in blob for x in ("adobe", "illustrator", "photoshop", "autocad", "office", "windows")
    ):
        return "digital_software"
    if store in ("Yandex Market", "Ozon", "Wildberries"):
        return "marketplace_digital"
    return "digital"


def resolve_catalog_kind(
    *,
    filters: CollectFilters | None,
    site_default: str = "digital",
    product_type: str = "digital",
    force_physical: bool = False,
) -> str:
    if filters is not None:
        if len(filters.catalog_kinds) == 1:
            return filters.primary_catalog_kind(site_default)
        if "physical" in filters.catalog_kinds and product_type == "physical_goods":
            return "physical"
    if force_physical:
        return "physical"
    if product_type in ("physical_goods",):
        return "physical"
    return site_default or "digital"


def save_catalog_item(
    store,
    name,
    url,
    price_native,
    currency,
    games,
    keys,
    *,
    product_type=None,
    brand=None,
    image_url=None,
    ngn_official=None,
    ngn_official_source=None,
    extra_notes="",
    catalog_kind: str | None = None,
    filters: CollectFilters | None = None,
    listing_description: str | None = None,
    seller_name: str | None = None,
    review_snippets: list[str] | None = None,
):
    if is_blocked_name(name):
        return None
    base = scraper.strip_suffix(name, [])
    brand = brand or scraper.series_of(base)
    game = scraper.game_folder_of(scraper.series_of(base), base)
    if product_type == "subscription":
        game = game or brand
    if norm_game(game) in games:
        return None
    edition = scraper.extract_edition(name)
    fulfillment = infer_fulfillment(name, url)
    if product_type is None:
        product_type = infer_product_type(name, fulfillment, store)
    platform = "Web" if product_type in ("subscription", "digital_software", "marketplace_digital") else "PC"
    t = (name or "").lower()
    for kw, plat in [
        ("ps5", "PS5"), ("ps4", "PS4"), ("xbox", "Xbox"), ("switch", "Switch"), ("steam", "PC"),
    ]:
        if kw in t:
            platform = plat
            break
    region = "Global"
    account_type = "personal"
    p = {
        "game": game,
        "edition": edition,
        "platform": platform,
        "region": region,
        "account_type": account_type,
        "name": name,
        "series": brand or scraper.series_of(base),
    }
    key = scraper.canonical_key(game, edition, platform, region, account_type)
    if key in keys:
        return None

    from crossref import fx_rates, to_rub

    rates = fx_rates()
    usd = None
    if currency and price_native is not None and currency.upper() in rates and "USD" in rates:
        usd = (price_native / rates[currency.upper()]) if currency.upper() != "USD" else price_native
        usd = round(usd, 2)
    if usd is None:
        return None
    price_rub = to_rub(price_native, currency) if price_native is not None else None
    if filters is not None and filters.primary_catalog_kind("digital") == "physical":
        if product_type == "marketplace_digital":
            product_type = "physical_goods"
    kind = catalog_kind or resolve_catalog_kind(
        filters=filters,
        site_default="digital",
        product_type=product_type,
    )
    if filters is not None:
        from collect.listing_signals import ListingSignals

        if not filters.match_listing(
            ListingSignals(
                name=name,
                brand=brand,
                series=p.get("series"),
                catalog_kind=kind,
                price_usd=usd,
                price_rub=price_rub,
            )
        ):
            return None
    prices = scraper.compute_prices(usd)
    price_ngn_fx = round(prices["price_ngn"], 2) if prices.get("price_ngn") else None

    root = catalog_dir(kind)
    series_dir = scraper.folder_safe(p["series"], 40) or "Other"
    game_dir = scraper.game_dir_name(game)
    dest = root / series_dir / game_dir / scraper.variant_name(p)
    if dest.exists():
        return None
    img_dir = dest / MEDIA_DIR_NAME
    img_dir.mkdir(parents=True, exist_ok=True)
    images = []
    if image_url:
        fn = scraper.download_image(image_url, img_dir, "cover.jpg")
        if fn:
            images.append(media_rel(fn))

    purchase_seed = []
    if price_native is not None and currency:
        link = {
            "store": store,
            "name": name,
            "url": url,
            "price_native": price_native,
            "currency": currency.upper(),
            "price_rub": to_rub(price_native, currency),
            "price_basis": "display_shelf",
        }
        if price_ngn_fx is not None:
            link["price_ngn_fx"] = price_ngn_fx
        if ngn_official is not None:
            link["price_ngn_official"] = ngn_official
            link["ngn_official_source"] = ngn_official_source
        purchase_seed.append(link)

    slug = scraper.slugify(f"{store}_{url.split('/')[-1][:40]}")
    if listing_description:
        listing_body = listing_description
    else:
        listing_body = ""

    doc = {
        "unique_key": key,
        "product_type": product_type,
        "fulfillment": fulfillment,
        "brand": brand,
        "catalog_source": store,
        "catalog_kind": kind,
        "name": name,
        "series": p["series"],
        "game": game,
        "edition": edition,
        "platform": platform,
        "drm": None,
        "region": region,
        "account_type": account_type,
        "listing_body": listing_body,
        "source_store": store,
        "source_url": url,
        "source_price_usd": prices["eneba_price_usd"],
        "source_price_native": price_native,
        "source_currency": currency,
        "ngn_official": ngn_official,
        "ngn_official_source": ngn_official_source,
        "eneba_url": None,
        "eneba_slug": None,
        "eneba_price_usd": prices["eneba_price_usd"],
        "price_ngn": ngn_official or prices["price_ngn"],
        "price_ngn_note": "official" if ngn_official else "from_usd_fx_1460_formula",
        "cost_rub": prices["cost_rub"],
        "yandex_selling_price_rub": prices["yandex_selling_price_rub"],
        "images": images,
        "yandex_offer": {
            "shopSku": slug,
            "name": name,
            "description": "",
            "vendor": store,
            "pictures": images,
            "price": {"value": prices["yandex_selling_price_rub"], "currencyId": "RUR"},
            "vat": "NOT_APPLICABLE",
            "type": "DIGITAL",
        },
        "purchase_links": purchase_seed,
        "notes": f"Discovered from {store} ({product_type}).",
    }
    if seller_name:
        doc["seller_name"] = seller_name
    if review_snippets:
        doc["review_snippets"] = review_snippets[:20]
    from catalog_enrich import enrich_product_dict

    enrich_product_dict(
        doc,
        extra_description="\n".join(
            x for x in (listing_description, extra_notes, seller_name) if x
        ),
    )
    dest.mkdir(parents=True, exist_ok=True)
    scraper.fetch_fx_rates()
    (dest / "product.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    keys[doc["unique_key"]] = doc
    games.add(norm_game(game))
    return dest


def load_catalog_url_index() -> set[str]:
    from catalog_identity import listing_dedupe_key
    from paths import iter_product_json_files

    keys: set[str] = set()
    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        u = doc.get("source_url")
        if not u:
            continue
        region_label = doc.get("activation_country") or doc.get("region") or "Global"
        keys.add(
            listing_dedupe_key(
                u.rstrip("/").lower(),
                str(region_label),
                doc.get("harvest_variants"),
            )
        )
    return keys


def save_shop_listing(
    store: str,
    name: str,
    url: str,
    price_native: float | None,
    currency: str,
    keys: dict,
    seen_urls: set[str],
    *,
    description: str = "",
    image_url: str | None = None,
    is_preorder: bool = False,
    release_date: str | None = None,
    status_label: str | None = None,
    catalog_kind: str = "digital",
    site_id: str | None = None,
    harvest_variants: dict[str, str] | None = None,
    harvest_listing_id: str | None = None,
):
    """Save one harvested shop listing (unique by URL + region + variant axes + unique_key)."""
    if is_blocked_name(name):
        return None
    from harvest.junk_listings import junk_url_reason
    from catalog_identity import folder_variant_extra, listing_dedupe_key, merge_harvest_variants
    from harvest_region import derive_harvest_region, site_id_from_store

    sid = site_id or site_id_from_store(store)
    store_key = (store or "").lower().replace(" ", "").replace("-", "")
    site_guess = sid
    if not site_guess:
        if "playasia" in store_key:
            site_guess = "playasia"
        elif "nuuvem" in store_key:
            site_guess = "nuuvem"
        elif "recharge" in store_key:
            site_guess = "recharge"
    if junk_url_reason(url, site_id=site_guess):
        return None
    norm_url = url.rstrip("/").lower()
    base = scraper.strip_suffix(name, [])
    game = scraper.game_folder_of(scraper.series_of(base), base)
    edition = scraper.extract_edition(name)
    platform = "PC"
    t = (name or "").lower()
    for kw, plat in [
        ("ps5", "PS5"), ("ps4", "PS4"), ("xbox", "Xbox"), ("switch", "Switch"), ("steam", "PC"),
    ]:
        if kw in t:
            platform = plat
            break
    harvest_region = derive_harvest_region(url=url, site_id=site_guess, store_label=store)
    region = harvest_region or "Global"
    account_type = "personal"
    p = {
        "game": game,
        "edition": edition,
        "platform": platform,
        "region": region,
        "account_type": account_type,
        "name": name,
        "series": scraper.series_of(base),
    }
    from catalog_enrich import enrich_product_dict

    from crossref import to_rub

    usd = None
    from crossref import fx_rates

    rates = fx_rates()
    if price_native is not None and currency and currency.upper() in rates:
        cur = currency.upper()
        usd = price_native if cur == "USD" else price_native / rates[cur]
        usd = round(usd, 2)
    if usd is None:
        return None
    prices = scraper.compute_prices(usd)
    root = catalog_dir(catalog_kind)
    series_dir = scraper.folder_safe(p["series"], 40) or "Other"
    game_dir = scraper.game_dir_name(game)
    img_dir_parent = root / series_dir / game_dir
    images = []
    slug = scraper.slugify(f"{store}_{url.split('/')[-1][:40]}")
    doc = {
        "unique_key": scraper.unique_key(p),
        "catalog_source": store,
        "catalog_kind": catalog_kind,
        "name": name,
        "series": p["series"],
        "game": game,
        "edition": edition,
        "platform": platform,
        "region": region,
        "account_type": account_type,
        "listing_body": (description or "").strip(),
        "source_store": store,
        "source_url": url,
        "source_price_usd": prices["eneba_price_usd"],
        "source_price_native": price_native,
        "source_currency": currency,
        "release_date": release_date,
        "type_label": status_label,
        "price_ngn": prices["price_ngn"],
        "cost_rub": prices["cost_rub"],
        "yandex_selling_price_rub": prices["yandex_selling_price_rub"],
        "images": images,
        "yandex_offer": {
            "shopSku": slug,
            "name": name,
            "description": "",
            "vendor": store,
            "pictures": images,
            "price": {"value": prices["yandex_selling_price_rub"], "currencyId": "RUR"},
            "vat": "NOT_APPLICABLE",
            "type": "DIGITAL",
        },
        "notes": f"Harvested from {store}.",
    }
    if harvest_listing_id:
        doc["harvest_listing_id"] = harvest_listing_id
    merged_variants = merge_harvest_variants(harvest_variants)
    if merged_variants:
        doc["harvest_variants"] = merged_variants
    if harvest_region:
        doc["harvest_region"] = harvest_region
    if site_guess:
        doc["harvest_site_id"] = site_guess
    if is_preorder:
        doc["is_preorder"] = True
    enrich_product_dict(doc, extra_description=description)
    dedupe = listing_dedupe_key(
        norm_url,
        doc.get("activation_country") or doc.get("region") or region,
        doc.get("harvest_variants"),
    )
    if dedupe in seen_urls:
        return None
    if doc["unique_key"] in keys:
        return None
    from catalog_identity import identity_axes_from_doc, variant_name_from_axes

    variant_folder = variant_name_from_axes(identity_axes_from_doc(doc))
    extra = folder_variant_extra(doc.get("harvest_variants"))
    if extra:
        variant_folder = scraper.folder_safe(f"{variant_folder}_{extra}")
    dest = img_dir_parent / variant_folder
    if dest.exists():
        return None
    img_dir = dest / MEDIA_DIR_NAME
    img_dir.mkdir(parents=True, exist_ok=True)
    if image_url:
        fn = scraper.download_image(image_url, img_dir, "cover.jpg")
        if fn:
            images.append(media_rel(fn))
            doc["images"] = images
            doc["yandex_offer"]["pictures"] = images
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "product.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    keys[doc["unique_key"]] = doc
    seen_urls.add(dedupe)
    return dest