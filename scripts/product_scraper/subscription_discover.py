"""Brand / subscription products from key resellers (not game-only discovery)."""
import json
import re
import urllib.parse
import urllib.request

import crossref
import scraper
from catalog_save import save_catalog_item
from crossref import royalcdkeys_search, _driffle_search, _kinguin_search, _gamivo_search
from store_discover import load_catalog_games

BRAND_QUERIES = [
    "Google One", "Canva Pro", "Netflix", "Spotify Premium", "YouTube Premium",
    "Microsoft 365", "Office 365", "ChatGPT Plus", "Adobe Creative Cloud",
    "Adobe Photoshop", "Adobe Illustrator", "Dropbox", "Notion", "Duolingo",
    "Disney Plus", "HBO Max", "Paramount Plus", "Apple TV", "iCloud",
    "PlayStation Plus", "Xbox Game Pass", "Nintendo Switch Online", "VPN",
    "NordVPN", "ExpressVPN", "Zoom", "LinkedIn Premium", "Grammarly",
]

SUB_RE = re.compile(
    r"\b(subscription|membership|premium|monthly|annual|yearly|account|"
    r"google one|canva|netflix|spotify|chatgpt|office 365|microsoft 365|"
    r"creative cloud|game pass|playstation plus|gift card|voucher|vpn|icloud)\b",
    re.I,
)


def is_brand_listing(name):
    return bool(SUB_RE.search(name or ""))


def _ef_search(query, limit=25):
    url = (
        "https://msearch.electronicfirst.com/indexes/products/search"
        f"?q={urllib.parse.quote(query)}&limit={limit}&attributesToRetrieve=*"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0", "Authorization": "Bearer " + crossref._EF_MEILI_KEY},
    )
    try:
        r = urllib.request.urlopen(req, timeout=25, context=crossref.ctx)
        j = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception:
        return []
    out = []
    for p in j.get("hits") or []:
        title = (p.get("titles") or {}).get("en")
        slug = p.get("slug")
        eur = ((p.get("prices") or {}).get("EUR") or {}).get("price")
        if title and slug and eur is not None:
            out.append({
                "store": "ElectronicFirst", "name": title,
                "url": f"https://www.electronicfirst.com/{slug}",
                "price_native": float(eur), "currency": "EUR",
            })
    return out


SEARCHERS = [
    ("Driffle", _driffle_search),
    ("RoyalCDKeys", royalcdkeys_search),
    ("ElectronicFirst", None),
    ("Kinguin", _kinguin_search),
    ("GAMIVO", _gamivo_search),
]


def discover_brands(limit=1000):
    games, keys = load_catalog_games()
    added = 0
    seen = set()
    for q in BRAND_QUERIES:
        if added >= limit:
            break
        sources = []
        sources.extend(_driffle_search(q))
        sources.extend(royalcdkeys_search(q))
        sources.extend(_ef_search(q))
        sources.extend(_kinguin_search(q))
        sources.extend(_gamivo_search(q))
        for hit in sources:
            if added >= limit:
                break
            name = hit.get("name") or ""
            if not is_brand_listing(name):
                continue
            url = hit.get("url") or ""
            if url in seen:
                continue
            seen.add(url)
            from brand_ngn_prices import lookup_official_ngn

            off = lookup_official_ngn(name)
            if save_catalog_item(
                hit.get("store") or "Unknown",
                name,
                url,
                hit["price_native"],
                hit["currency"],
                games,
                keys,
                product_type="subscription",
                brand=scraper.series_of(scraper.strip_suffix(name, [])),
                ngn_official=off["ngn"] if off else None,
                ngn_official_source=off["source"] if off else None,
            ):
                added += 1
    return added