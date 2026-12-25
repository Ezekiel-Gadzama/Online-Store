"""Discover new catalog items from configured third-party stores (not already on disk)."""
import json
import re
import uuid
from pathlib import Path

import crossref
import scraper
from crossref import get_json, http_get, to_rub
from adapters.gameflip_adapter import gameflip_fetch_listings
from headless import chrome_fetch

ROOT = scraper.ROOT
PRODUCTS_DIR = scraper.PRODUCTS_DIR
EF_KEY = crossref._EF_MEILI_KEY

STORES = [
    "Steam", "Driffle", "Loaded", "G2A", "Kinguin", "GAMIVO", "K4G",
    "RoyalCDKeys", "ElectronicFirst", "GG.deals", "Gameflip", "Rockstar",
]


def norm_game(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def load_catalog_games():
    from paths import iter_product_json_files

    games = set()
    keys = scraper.load_existing_keys()
    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        games.add(norm_game(doc.get("game")))
    return games, keys


def _usd_from_native(amount, currency):
    rub = to_rub(amount, currency)
    rates = crossref.fx_rates()
    if rub is None or "RUB" not in rates:
        return None
    usd = rub / rates["RUB"]
    return round(usd, 2)


def guess_platform(title):
    t = (title or "").lower()
    for kw, plat in [
        ("ps5", "PS5"), ("ps4", "PS4"), ("xbox series", "Xbox Series"),
        ("xbox one", "Xbox One"), ("switch", "Switch"), ("steam", "PC"),
    ]:
        if kw in t:
            return plat
    return "PC"


def is_blocked_name(name):
    nm = (name or "").lower()
    return bool(re.search(r"\b(random|mystery|vpn|try to get|raffle)\b", nm))


def save_external(store, name, url, price_native, currency, games, keys, image_url=None, filters=None):
    if is_blocked_name(name):
        return None
    base = scraper.strip_suffix(name, [])
    game = scraper.game_folder_of(scraper.series_of(base), base)
    if norm_game(game) in games:
        return None
    edition = scraper.extract_edition(name)
    platform = guess_platform(name)
    region = "Global"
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
    key = scraper.canonical_key(game, edition, platform, region, account_type)
    if key in keys:
        return None
    usd = _usd_from_native(price_native, currency)
    if usd is None:
        return None
    from crossref import to_rub

    rub = to_rub(price_native, currency)
    kind = "digital"
    if filters is not None:
        kind = filters.primary_catalog_kind("digital")
        from collect.listing_signals import ListingSignals

        if not filters.match_listing(
            ListingSignals(
                name=name,
                series=p.get("series"),
                catalog_kind=kind,
                price_usd=usd,
                price_rub=rub,
            )
        ):
            return None
    from paths import catalog_dir

    prices = scraper.compute_prices(usd)
    series_dir = scraper.folder_safe(p["series"], 40) or "Other"
    game_dir = scraper.game_dir_name(game)
    dest = catalog_dir(kind) / series_dir / game_dir / scraper.variant_name(p)
    if dest.exists():
        return None
    from catalog_media import MEDIA_DIR_NAME, media_rel

    img_dir = dest / MEDIA_DIR_NAME
    img_dir.mkdir(parents=True, exist_ok=True)
    images = []
    if image_url:
        fn = scraper.download_image(image_url, img_dir, "cover.jpg")
        if fn:
            images.append(media_rel(fn))
    slug = scraper.slugify(f"{store}_{url.split('/')[-1][:40]}")
    desc_lines = [
        name,
        "",
        f"Source: {store}",
        f"Listing: {url}",
        f"Price at discovery: {price_native} {currency}",
    ]
    doc = {
        "unique_key": key,
        "catalog_source": store,
        "name": name,
        "series": p["series"],
        "game": game,
        "edition": edition,
        "platform": platform,
        "drm": None,
        "region": region,
        "account_type": account_type,
        "listing_body": "",
        "source_store": store,
        "source_url": url,
        "source_price_native": price_native,
        "source_currency": currency,
        "eneba_url": None,
        "eneba_slug": None,
        "eneba_price_usd": prices["eneba_price_usd"],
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
        "notes": f"Discovered from {store} (not in eneba catalog).",
    }
    from catalog_enrich import enrich_product_dict

    enrich_product_dict(doc)
    dest.mkdir(parents=True, exist_ok=True)
    scraper.fetch_fx_rates()
    (dest / "product.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    keys[doc["unique_key"]] = doc
    games.add(norm_game(game))
    return dest


def discover_driffle(limit, games, keys, filters=None):
    added = 0
    page = 1
    uid = str(uuid.uuid4())
    while added < limit and page < 80:
        url = (
            f"https://api.driffle.com/public/catalog/v2/products?uId={uid}"
            f"&page={page}&limit=50"
        )
        try:
            j = get_json(url)
        except Exception:
            break
        for p in j.get("products") or []:
            if added >= limit:
                break
            title = p.get("title")
            if norm_game(scraper.strip_suffix(title, [])) in games:
                continue
            slug = p.get("slug")
            price = p.get("price")
            if not title or not slug or price is None:
                continue
            if save_external(
                "Driffle", title, f"https://www.driffle.com/product/{slug}",
                float(price), "EUR", games, keys,
                p.get("image") or p.get("coverImageOriginal"),
                filters=filters,
            ):
                added += 1
        page += 1
    return added


def discover_royalcdkeys(limit, games, keys, filters=None):
    added = 0
    page = 1
    while added < limit and page < 40:
        url = f"https://royalcdkeys.com/products.json?limit=250&page={page}"
        try:
            raw = http_get(url).decode("utf-8", "ignore")
            j = json.loads(raw)
        except Exception:
            break
        products = j.get("products") or []
        if not products:
            break
        for p in products:
            if added >= limit:
                break
            title = p.get("title")
            if norm_game(scraper.strip_suffix(title, [])) in games:
                continue
            handle = p.get("handle")
            variants = p.get("variants") or []
            price = variants[0].get("price") if variants else None
            if not title or not handle or price is None:
                continue
            img = (p.get("images") or [{}])[0].get("src")
            if save_external(
                "RoyalCDKeys", title, f"https://royalcdkeys.com/products/{handle}",
                float(price), "EUR", games, keys, img,
                filters=filters,
            ):
                added += 1
        page += 1
    return added


def discover_electronicfirst(limit, games, keys, filters=None):
    added = 0
    offset = 0
    while added < limit and offset < 5000:
        url = (
            "https://msearch.electronicfirst.com/indexes/products/search"
            f"?q=&limit=50&offset={offset}&attributesToRetrieve=*"
        )
        import urllib.request
        req = urllib.request.Request(
            url, headers={
                "User-Agent": "Mozilla/5.0",
                "Authorization": "Bearer " + EF_KEY,
            },
        )
        try:
            r = urllib.request.urlopen(req, timeout=25, context=crossref.ctx)
            j = json.loads(r.read().decode("utf-8", "ignore"))
        except Exception:
            break
        hits = j.get("hits") or []
        if not hits:
            break
        for p in hits:
            if added >= limit:
                break
            title = (p.get("titles") or {}).get("en")
            if norm_game(scraper.strip_suffix(title or "", [])) in games:
                continue
            slug = p.get("slug")
            eur = ((p.get("prices") or {}).get("EUR") or {}).get("price")
            if not title or not slug or eur is None:
                continue
            if save_external(
                "ElectronicFirst", title, f"https://www.electronicfirst.com/{slug}",
                float(eur), "EUR", games, keys,
                filters=filters,
            ):
                added += 1
        offset += 50
    return added


def discover_ggdeals(limit, games, keys, filters=None):
    added = 0
    page = 1
    card_re = re.compile(
        r'<a class="main-image" href="/game/([a-z0-9\-]+)/".*?'
        r'<a class="title-inner"[^>]*>([^<]+)</a>.*?'
        r'Current price: </span>([\d,]+)€',
        re.S,
    )
    while added < limit and page < 30:
        url = f"https://gg.deals/games/?sort=rank&page={page}"
        h = chrome_fetch(url, virtual_time_ms=25000, timeout=60)
        cards = card_re.findall(h or "")
        if not cards:
            break
        for slug, name, price in cards:
            if added >= limit:
                break
            if norm_game(scraper.strip_suffix(name, [])) in games:
                continue
            p = float(price.replace(",", "."))
            if save_external(
                "GG.deals", name, f"https://gg.deals/game/{slug}/", p, "EUR", games, keys,
                filters=filters,
            ):
                added += 1
        page += 1
    return added


def discover_from_search(store, fn, limit, games, keys, filters=None):
    """Walk Steam specials + single-char queries for headless/API search stores."""
    added = 0
    seeds = list("abcdefghijklmnopqrstuvwxyz0123456789")
    seeds += ["war", "sim", "rpg", "fps", "racing", "horror", "sport", "craft"]
    if filters and filters.query:
        seeds = [filters.query] + seeds
    seen_urls = set()
    for q in seeds:
        if added >= limit:
            break
        for hit in fn(q):
            if added >= limit:
                break
            url = hit.get("url")
            name = hit.get("name")
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            if norm_game(scraper.strip_suffix(name or "", [])) in games:
                continue
            if save_external(
                store, name, url,
                hit["price_native"], hit["currency"], games, keys,
                filters=filters,
            ):
                added += 1
    return added


def discover_gameflip_browse(limit, games, keys, filters=None):
    added = 0
    page = 1
    while added < limit and page < 40:
        url = f"https://gameflip.com/shop/games?status=onsale&limit=48&page={page}"
        for row in gameflip_fetch_listings(url):
            if added >= limit:
                break
            name = row["name"]
            if norm_game(scraper.strip_suffix(name, [])) in games:
                continue
            if save_external(
                "Gameflip", name, row["url"],
                row["price_native"], row["currency"], games, keys,
                filters=filters,
            ):
                added += 1
        page += 1
    return added


def discover_rockstar(limit, games, keys, filters=None):
    from adapters.rockstar_adapter import rockstar_catalog, _price_for_slug
    added = 0
    for title, slug in rockstar_catalog():
        if added >= limit:
            break
        if norm_game(scraper.strip_suffix(title, [])) in games:
            continue
        eur = _price_for_slug(slug)
        if eur is None:
            continue
        if save_external(
            "Rockstar", title, f"https://store.rockstargames.com/game/{slug}",
            eur, "EUR", games, keys,
            filters=filters,
        ):
            added += 1
    return added


def run_discover(store, limit=500, filters=None):
    games, keys = load_catalog_games()
    print(f"[discover] {store} target={limit} (catalog games={len(games)})", flush=True)
    if store == "Driffle":
        n = discover_driffle(limit, games, keys, filters=filters)
    elif store == "RoyalCDKeys":
        n = discover_royalcdkeys(limit, games, keys, filters=filters)
    elif store == "ElectronicFirst":
        n = discover_electronicfirst(limit, games, keys, filters=filters)
    elif store == "GG.deals":
        n = discover_ggdeals(limit, games, keys, filters=filters)
    elif store == "Gameflip":
        n = discover_gameflip_browse(limit, games, keys, filters=filters)
    elif store == "Rockstar":
        n = discover_rockstar(limit, games, keys, filters=filters)
    elif store == "Steam":
        n = discover_from_search("Steam", crossref.steam_search, limit, games, keys, filters=filters)
    elif store == "Loaded":
        n = discover_from_search("Loaded", crossref._loaded_search, limit, games, keys, filters=filters)
    elif store == "G2A":
        n = discover_from_search("G2A", crossref._g2a_search, limit, games, keys, filters=filters)
    elif store == "Kinguin":
        n = discover_from_search("Kinguin", crossref._kinguin_search, limit, games, keys, filters=filters)
    elif store == "GAMIVO":
        n = discover_from_search("GAMIVO", crossref._gamivo_search, limit, games, keys, filters=filters)
    elif store == "K4G":
        n = discover_from_search("K4G", crossref._k4g_search, limit, games, keys, filters=filters)
    else:
        n = 0
    print(f"[discover] {store} added {n}", flush=True)
    return n


def run_all_discover(limit_per_store=500):
    totals = {}
    for store in STORES:
        totals[store] = run_discover(store, limit_per_store)
    print("discover totals:", totals, flush=True)
    return totals


if __name__ == "__main__":
    import sys
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    run_all_discover(lim)