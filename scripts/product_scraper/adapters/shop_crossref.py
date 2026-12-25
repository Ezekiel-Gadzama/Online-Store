"""Crossref search helpers for Startselect + 10 new shops."""
from __future__ import annotations

import re
import urllib.parse

from crossref import http_get, to_rub
from headless import chrome_fetch

_SHOPS = {
    "Startselect": "https://www.startselect.com/gb-en/search?query=",
    "CDKeys": "https://www.cjs-cdkeys.com/search?q=",
    "Instant Gaming": "https://www.instant-gaming.com/en/search/?q=",
    "MMOGA": "https://www.mmoga.com/search.html?search=",
    "SEAGM": "https://www.seagm.com/search?keyword=",
    "OffGamers": "https://www.offgamers.com/search?q=",
    "HRK Game": "https://www.hrkgame.com/en/products/search?q=",
    "Difmark": "https://difmark.com/search?q=",
    "Play-Asia": "https://www.play-asia.com/search/?searchtext=",
    "Recharge.com": "https://www.recharge.com/en/gb/search?query=",
    "Nuuvem": "https://www.nuuvem.com/br-en/search?q=",
}

_CARD = re.compile(
    r'href="(https?://[^"]+|/[^"]+)"[^>]*>[\s\S]{0,250}?(?:€|EUR|\$)\s*([\d.,]+)',
    re.I,
)
_NAME = re.compile(r'data-product-name="([^"]+)".*?data-product-price="([\d.]+)"', re.S | re.I)


def _parse_hits(html: str, store: str, base: str) -> list[dict]:
    out: list[dict] = []
    for title, price in _NAME.findall(html or "")[:12]:
        try:
            p = float(price)
        except ValueError:
            continue
        out.append({
            "store": store,
            "name": title,
            "url": base,
            "price_native": p,
            "currency": "EUR",
            "price_rub": to_rub(p, "EUR"),
        })
    for href, price in _CARD.findall(html or "")[:15]:
        if any(x in href for x in ("login", "cart", "javascript")):
            continue
        if href.startswith("/"):
            href = base.rstrip("/") + href
        try:
            p = float(price.replace(",", "."))
        except ValueError:
            continue
        name = href.rsplit("/", 1)[-1].replace("-", " ")[:120]
        out.append({
            "store": store,
            "name": name,
            "url": href,
            "price_native": p,
            "currency": "EUR",
            "price_rub": to_rub(p, "EUR"),
        })
    return out


def make_shop_searcher(store: str, search_tpl: str):
    def fn(query: str) -> list[dict]:
        try:
            url = search_tpl + urllib.parse.quote(query)
            html = chrome_fetch(url, virtual_time_ms=22000, timeout=75)
            if not html:
                html = http_get(url, timeout=40).decode("utf-8", "ignore")
            base = search_tpl.split("/search")[0].split("/catalogsearch")[0]
            return _parse_hits(html, store, base)
        except Exception as e:
            print(f"  [{store.lower()}] ERR {repr(e)[:90]}")
            return []

    return fn


def all_shop_searchers() -> list[tuple[str, callable]]:
    return [(store, make_shop_searcher(store, tpl)) for store, tpl in _SHOPS.items()]