"""Parse Yandex Market search HTML (productSnippet zone-data)."""
import html
import json
import re
import urllib.parse

SNIPPET_RE = re.compile(
    r'data-zone-name="productSnippet"[^>]*data-zone-data="(\{.*?\})"',
    re.S,
)


def _display_rub_price(zone):
    """Lowest price shown on the snippet (sale, Pay, promo — not list/strikethrough alone)."""
    values = []
    for raw in (zone.get("price"),):
        if raw is not None:
            try:
                values.append(int(raw))
            except (TypeError, ValueError):
                pass
    for ap in zone.get("additionalPrices") or []:
        pv = ap.get("priceValue")
        if pv is None:
            continue
        try:
            values.append(int(pv))
        except (TypeError, ValueError):
            continue
    if not values:
        return None
    return min(values)


def _product_url(zone):
    mid = zone.get("modelId") or zone.get("omodelId")
    if mid:
        return f"https://market.yandex.ru/product/{mid}"
    sku = zone.get("marketSku") or zone.get("oskuId")
    if sku:
        return f"https://market.yandex.ru/product/{sku}"
    title = zone.get("title") or ""
    return "https://market.yandex.ru/search?text=" + urllib.parse.quote(title)


def parse_search_snippets(page_html):
    out = []
    seen = set()
    for m in SNIPPET_RE.finditer(page_html or ""):
        raw = html.unescape(m.group(1))
        try:
            zone = json.loads(raw)
        except json.JSONDecodeError:
            continue
        deliveries = zone.get("availableDelivery") or []
        if deliveries:
            dtype = deliveries[0].get("type")
            if dtype not in (None, "DOWNLOADABLE", "DIGITAL"):
                continue
        title = (zone.get("title") or "").strip()
        if not title:
            continue
        price = _display_rub_price(zone)
        if price is None:
            continue
        url = _product_url(zone)
        key = (title, price, url)
        if key in seen:
            continue
        seen.add(key)
        subtitle = (zone.get("subtitle") or zone.get("snippet") or "").strip()
        seller = (zone.get("shopName") or zone.get("supplierName") or "").strip()
        reviews: list[str] = []
        for reason in zone.get("reasonsToBuy") or []:
            if isinstance(reason, str) and reason.strip():
                reviews.append(reason.strip()[:300])
            elif isinstance(reason, dict):
                t = reason.get("text") or reason.get("title") or ""
                if t:
                    reviews.append(str(t).strip()[:300])
        rating = zone.get("rating") or zone.get("ratingValue")
        rc = zone.get("reviewsCount") or zone.get("opinions")
        if rating is not None:
            reviews.append(f"rating {rating}" + (f" ({rc} reviews)" if rc else ""))
        for key in ("shortDescription", "description", "specs"):
            extra = zone.get(key)
            if isinstance(extra, str) and extra.strip() and extra.strip() not in subtitle:
                reviews.append(extra.strip()[:240])
        out.append({
            "name": title,
            "url": url,
            "price_native": float(price),
            "currency": "RUB",
            "price_is_display": True,
            "description": subtitle,
            "seller_name": seller,
            "review_snippets": reviews[:12],
        })
    return out