"""Discover digital goods on Yandex Market, Ozon, Wildberries (direct RU egress)."""
import html
import json
import os
import re
import urllib.parse

from catalog_save import save_catalog_item
from headless import chrome_fetch
from store_discover import load_catalog_games
from yandex_market_parse import parse_search_snippets

RU_PROXY = os.environ.get("RU_HEADLESS_PROXY", "")

YANDEX_SEEDS = [
    "Adobe Illustrator", "Adobe Photoshop", "Adobe Premiere", "Adobe Creative Cloud",
    "Autocad", "Microsoft Office", "Microsoft 365", "Windows 11 Pro",
    "Google One", "Google Play", "Canva Pro", "ChatGPT Plus", "ChatGPT",
    "Netflix подписка", "Spotify Premium", "YouTube Premium", "Discord Nitro",
    "PlayStation Plus", "Xbox Game Pass", "Nintendo Switch Online",
    "Steam пополнение", "Steam ключ", "EA Play", "VPN подписка", "NordVPN",
    "Kaspersky", "ESET", "Notion", "Zoom", "Figma", "Midjourney",
    "цифровой товар", "электронный ключ", "подписка", "бессрочная лицензия",
    "аккаунт Netflix", "аккаунт Spotify", "iCloud", "Apple Music",
]

OZON_SEEDS = [
    "цифровой товар", "подписка", "ключ steam", "google play", "itunes",
    "microsoft office", "adobe", "canva", "chatgpt", "vpn",
]

WB_SEEDS = [
    "цифровой товар", "подписка steam", "ключ активации", "подарочная карта",
    "microsoft office", "antivirus",
]


def ru_fetch(url, virtual_time_ms=35000, timeout=90):
    return chrome_fetch(url, virtual_time_ms=virtual_time_ms, timeout=timeout, proxy=RU_PROXY)


def discover_yandex(limit, games, keys, filters=None):
    added = 0
    seen_urls = set()
    seeds = list(YANDEX_SEEDS)
    if filters and filters.query:
        seeds = [filters.query] + seeds
    for q in seeds:
        if added >= limit:
            break
        page = 1
        while added < limit and page <= 8:
            url = (
                "https://market.yandex.ru/search?text="
                + urllib.parse.quote(q)
                + f"&page={page}"
            )
            html_text = ru_fetch(url, virtual_time_ms=45000)
            if not html_text or len(html_text) < 50000:
                break
            hits = parse_search_snippets(html_text)
            if not hits:
                break
            for hit in hits:
                if added >= limit:
                    break
                if hit["url"] in seen_urls:
                    continue
                seen_urls.add(hit["url"])
                if save_catalog_item(
                    "Yandex Market",
                    hit["name"],
                    hit["url"],
                    hit["price_native"],
                    hit["currency"],
                    games,
                    keys,
                    product_type="marketplace_digital",
                    extra_notes="Price = lowest RUB shown on card (sale / Pay / discount).",
                    filters=filters,
                    listing_description=hit.get("description"),
                    seller_name=hit.get("seller_name"),
                    review_snippets=hit.get("review_snippets"),
                ):
                    added += 1
            page += 1
    if added < limit:
        page = 1
        cat = "https://market.yandex.ru/catalog--tsifrovye-tovary/54496/list"
        while added < limit and page <= 12:
            html_text = ru_fetch(f"{cat}?page={page}", virtual_time_ms=45000)
            hits = parse_search_snippets(html_text or "")
            if not hits:
                break
            for hit in hits:
                if added >= limit:
                    break
                if hit["url"] in seen_urls:
                    continue
                seen_urls.add(hit["url"])
                if save_catalog_item(
                    "Yandex Market",
                    hit["name"],
                    hit["url"],
                    hit["price_native"],
                    hit["currency"],
                    games,
                    keys,
                    product_type="marketplace_digital",
                    extra_notes="Price = lowest RUB shown on card (sale / Pay / discount).",
                    filters=filters,
                    listing_description=hit.get("description"),
                    seller_name=hit.get("seller_name"),
                    review_snippets=hit.get("review_snippets"),
                ):
                    added += 1
            page += 1
    return added


OZON_TILE = re.compile(
    r'href="(/product/[^"?]+)[^"]*"[\s\S]{0,12000}?'
    r'tsHeadline500Medium[^>]*>([\d\s\u202f\u2009 ]+)\s*₽[\s\S]{0,6000}?'
    r'tsBody500Medium">([^<]{5,280})<',
    re.I,
)


def _rub_amount(s):
    return float(re.sub(r"[\s\u202f\u2009\u200a ]", "", s))


def _parse_ozon_search(html_text):
    out = []
    seen = set()
    for path, price_s, title in OZON_TILE.findall(html_text or ""):
        path = path.split("?")[0]
        if not path.endswith("/"):
            path += "/"
        if path in seen:
            continue
        seen.add(path)
        try:
            rub = _rub_amount(price_s)
        except ValueError:
            continue
        title = re.sub(r"\s+", " ", title).strip()
        if not title:
            continue
        out.append({
            "name": title,
            "url": "https://www.ozon.ru" + path,
            "price_native": rub,
            "currency": "RUB",
        })
    return out


def discover_ozon(limit, games, keys, filters=None):
    added = 0
    seen = set()
    seeds = list(OZON_SEEDS)
    if filters and filters.query:
        seeds = [filters.query] + seeds
    for q in seeds:
        if added >= limit:
            break
        url = "https://www.ozon.ru/search/?text=" + urllib.parse.quote(q) + "&from_global=true"
        html_text = ru_fetch(url, virtual_time_ms=40000)
        for hit in _parse_ozon_search(html_text):
            if added >= limit:
                break
            if hit["url"] in seen:
                continue
            seen.add(hit["url"])
            if save_catalog_item(
                "Ozon", hit["name"], hit["url"], hit["price_native"], hit["currency"],
                games, keys, product_type="marketplace_digital",
                filters=filters,
            ):
                added += 1
    return added


def _parse_wb_search(html_text):
    """WB 2025+ product cards: aria-label title, sale price in product-card-price."""
    out = []
    seen = set()
    for chunk in re.split(r'<article class="product-card', html_text or ""):
        nm = re.search(r'data-nm-id="(\d+)"', chunk)
        if not nm:
            continue
        nm_id = nm.group(1)
        label = re.search(r'aria-label="([^"]{4,250})"', chunk)
        title = label.group(1).strip() if label else ""
        if not title:
            alt = re.search(r'<img[^>]+alt="([^"]{4,250})"', chunk)
            title = alt.group(1).strip() if alt else ""
        if not title:
            continue
        purl = f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx"
        if purl in seen:
            continue
        price_m = re.search(
            r'data-testid="product-card-price"[\s\S]*?'
            r'<ins class="mo-typography[^>]*>([^<]+)</ins>',
            chunk,
        )
        if not price_m:
            continue
        try:
            rub = float(re.sub(r"\D", "", html.unescape(price_m.group(1))))
        except ValueError:
            continue
        if rub <= 0:
            continue
        seen.add(purl)
        out.append({
            "name": title,
            "url": purl,
            "price_native": rub,
            "currency": "RUB",
        })
    return out


def discover_wildberries(limit, games, keys, filters=None):
    added = 0
    seen = set()
    seeds = list(WB_SEEDS)
    if filters and filters.query:
        seeds = [filters.query] + seeds
    for q in seeds:
        if added >= limit:
            break
        url = "https://www.wildberries.ru/catalog/0/search.aspx?search=" + urllib.parse.quote(q)
        html_text = ru_fetch(url, virtual_time_ms=50000)
        for hit in _parse_wb_search(html_text):
            if added >= limit:
                break
            if hit["url"] in seen:
                continue
            seen.add(hit["url"])
            if save_catalog_item(
                "Wildberries", hit["name"], hit["url"], hit["price_native"], hit["currency"],
                games, keys, product_type="marketplace_digital",
                extra_notes="Price = sale row on product card (₽).",
                filters=filters,
            ):
                added += 1
    return added


def run_ru_markets(yandex=500, ozon=500, wb=500):
    games, keys = load_catalog_games()
    return {
        "Yandex Market": discover_yandex(yandex, games, keys),
        "Ozon": discover_ozon(ozon, games, keys),
        "Wildberries": discover_wildberries(wb, games, keys),
    }