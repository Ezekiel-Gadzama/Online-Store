"""Rockstar Games Store — tiny catalog, prices from product-page HTML."""
import html
import json
import re

from headless import chrome_fetch

_CATALOG = None
_PRICE_CACHE = {}

_SLUG_TITLE = [
    ("Grand Theft Auto V", "buy-gta-v"),
    ("Grand Theft Auto VI", "buy-gta-vi"),
    ("Red Dead Redemption 2", "buy-red-dead-redemption-2"),
    ("Red Dead Redemption", "buy-red-dead-redemption"),
    ("Bully: Scholarship Edition", "buy-bully-scholarship-edition"),
    ("Grand Theft Auto Online Shark Cash Cards", "buy-gta-v-shark-cash-cards"),
    ("Red Dead Online Gold Bars", "buy-red-dead-online-gold-bars"),
]


def rockstar_catalog():
    global _CATALOG
    if _CATALOG is not None:
        return _CATALOG
    found = list(_SLUG_TITLE)
    try:
        h = chrome_fetch("https://store.rockstargames.com/", virtual_time_ms=20000, timeout=60)
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
        if m:
            stack = [json.loads(m.group(1))]
            while stack:
                o = stack.pop()
                if isinstance(o, dict):
                    title = o.get("title")
                    slug = o.get("slug")
                    if (
                        isinstance(title, str)
                        and isinstance(slug, str)
                        and slug.startswith("buy-")
                        and len(title) > 3
                    ):
                        found.append((html.unescape(title.strip()), slug))
                    stack.extend(o.values())
                elif isinstance(o, list):
                    stack.extend(o)
    except Exception:
        pass
    dedup = {}
    for title, slug in found:
        dedup[slug] = title
    _CATALOG = [(t, s) for s, t in dedup.items()]
    return _CATALOG


def _price_for_slug(slug):
    if slug in _PRICE_CACHE:
        return _PRICE_CACHE[slug]
    h = chrome_fetch(
        f"https://store.rockstargames.com/game/{slug}",
        virtual_time_ms=15000,
        timeout=60,
    )
    eur = []
    for m in re.finditer(r"€\s*([\d][\d.,]*)", h):
        try:
            eur.append(float(m.group(1).replace(",", "")))
        except Exception:
            pass
    price = min(eur) if eur else None
    _PRICE_CACHE[slug] = price
    return price


def rockstar_search(query):
    from crossref import match_score, to_rub

    out = []
    for title, slug in rockstar_catalog():
        if match_score(title, query) < 0.5:
            continue
        eur = _price_for_slug(slug)
        if eur is None:
            continue
        out.append({
            "store": "Rockstar",
            "name": title,
            "url": f"https://store.rockstargames.com/game/{slug}",
            "price_native": eur,
            "currency": "EUR",
            "price_rub": to_rub(eur, "EUR"),
        })
    return out