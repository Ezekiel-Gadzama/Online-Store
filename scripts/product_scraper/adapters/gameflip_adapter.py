"""Gameflip listing parse helpers (shop search + browse)."""
import html
import re
import urllib.parse

from headless import chrome_fetch

_LISTING_END = "</div></div></div></div></div></div>"


def _parse_usd_amount(raw):
    """Parse '$1.000000.' / '1,234.56' style strings safely."""
    if not raw:
        return None
    s = str(raw).strip().replace(",", "").rstrip(".")
    m = re.match(r"^(\d+(?:\.\d+)?)", s)
    if not m:
        return None
    try:
        v = float(m.group(1))
        return v if v > 0 else None
    except ValueError:
        return None


def _parse_listings(page_html):
    out = []
    if not page_html:
        return out
    for block in re.findall(
        r'class="listing-detail view-list col-12">(.*?)' + re.escape(_LISTING_END),
        page_html,
        re.S,
    ):
        url_m = re.search(r'href="(/item/[^"]+)"', block)
        if not url_m:
            continue
        name = None
        price = None
        currency = "USD"
        for title_m in re.finditer(r'title="([^"]+)"', block):
            t = html.unescape(title_m.group(1))
            pm = re.match(r"^\$([\d.,]+)\s*USD\s+(.+)$", t.strip())
            if pm:
                price = _parse_usd_amount(pm.group(1))
                name = pm.group(2).strip()
                if price is not None:
                    break
            if not name and len(t) > 4 and not t.startswith("$"):
                name = t.strip()
        if name is None:
            dm = re.search(r'class="item-description[^"]*"[^>]*>([^<]+)<', block)
            if dm:
                name = html.unescape(dm.group(1).strip())
        if price is None:
            pm2 = re.search(r"\$([\d.,]+)", block)
            if pm2:
                price = _parse_usd_amount(pm2.group(1))
        if not name:
            continue
        if price is None or price <= 0:
            continue
        path = url_m.group(1)
        out.append({
            "name": name,
            "url": "https://gameflip.com" + path,
            "price_native": price,
            "currency": currency,
        })
    return out


def gameflip_fetch_listings(url, virtual_time_ms=35000, timeout=90):
    h = ""
    for vt in (virtual_time_ms, virtual_time_ms + 15000):
        h = chrome_fetch(url, virtual_time_ms=vt, timeout=timeout)
        if h and not h.startswith("__ERR__") and "listing-detail view-list" in h:
            break
    return _parse_listings(h)


def gameflip_search(query):
    url = "https://gameflip.com/shop?query=" + urllib.parse.quote(query)
    rows = gameflip_fetch_listings(url)
    return [
        {**r, "store": "Gameflip", "price_rub": None}
        for r in rows
    ]