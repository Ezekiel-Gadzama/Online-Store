"""Enumerate product URLs from the 11 new digital shops (priority: pre-order / trending)."""
from __future__ import annotations

import json
import os
import re
import uuid
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

from headless import chrome_fetch

_CARD_LINK = re.compile(
    r'href="([^"]+)"[^>]*>[\s\S]{0,400}?(?:€|EUR|\$|USD|£|GBP)\s*([\d.,]+)',
    re.I,
)
_TITLE_PRICE = re.compile(
    r'data-product-name="([^"]+)"[^>]*data-product-price="([\d.]+)"',
    re.I,
)
_HREF_PRODUCT = re.compile(
    r'href="(/[^"#?]+/(?:product|products|p|game|games|en/\d+)[^"]+)"',
    re.I,
)
_IG_BUY = re.compile(r'href="(/en/\d+-[^"]+)"', re.I)
_MMOGA = re.compile(
    r'href="((?:https://www\.mmoga\.com)?/[A-Za-z0-9_\-/]+\.html)"',
    re.I,
)
_NUUVEM_P = re.compile(r'href="(https://www\.nuuvem\.com/[a-z\-]+/p/[^"]+)"', re.I)
_PLAYASIA = re.compile(
    r'href="((?:https://www\.play-asia\.com)?/(?:en/)?[a-z0-9_\-/]+/\d{2}/[a-z0-9]+)"',
    re.I,
)
_PLAYASIA_PATH = re.compile(
    r"(/en/[a-z0-9_\-/]+/(?!00/|14/)\d{2}/[a-z0-9]+)",
    re.I,
)
_JSON_LD_URL = re.compile(r'"url"\s*:\s*"(https?://[^"]+)"', re.I)
_RECHARGE = re.compile(
    r'href="(https://www\.recharge\.com/en/[a-z]{2}/[a-z0-9\-/]+)"',
    re.I,
)
_CDKEYS_HTML = re.compile(
    r'href="(https://www\.cdkeys\.com/(?![a-z\-]+(?:\?|$))[a-z0-9\-/]+\.html)"',
    re.I,
)
_CJS_HTML = re.compile(
    r'href="((?:https://www\.cjs-cdkeys\.com)?/(?:products/[^"?#]+\.html|pages/Buy-[^"?#]+))"',
    re.I,
)
_STARTSELECT = re.compile(
    r'href="(https://(?:www\.)?startselect\.com/[^"]+?/product/[^"?#]+)"',
    re.I,
)
_STARTSELECT_GB = re.compile(
    r'href="(https://(?:www\.)?startselect\.com/gb-en/[a-z0-9\-]+/\d+)"',
    re.I,
)
_STARTSELECT_HUB = re.compile(
    r'href="(https://(?:www\.)?startselect\.com/gb-en/(?:digital-games|playstation|xbox-games|xbox|switch|switch-2|gift-cards|game-points|nintendo)(?:/[^"?#]*)?)"',
    re.I,
)
_STARTSELECT_SKIP_SEG = frozenset(
    {
        "cart",
        "login",
        "account",
        "help",
        "blog",
        "customer",
        "search",
        "wishlist",
        "faq",
        "contact",
        "checkout",
        "legal",
        "privacy",
        "terms",
    }
)
_SEAGM = re.compile(
    r'href="((?:https://www\.seagm\.com)?/(?:[a-z]{2}(?:-[a-z]{2})?/)?'
    r"[a-z0-9][a-z0-9\-]*(?:/[a-z0-9][a-z0-9\-]*)*)\"",
    re.I,
)
_HRK_HTML = re.compile(r'href="(https://www\.hrkgame\.com/[^"?#]+\.html)"', re.I)
_DIFMARK = re.compile(
    r'href="(https://difmark\.com/(?:digital/)?[a-z0-9\-]+/[^"?#]+)"',
    re.I,
)
_OFFG = re.compile(r'href="(https://www\.offgamers\.com/(?:[a-z]{2}/)?[^"?#]+)"', re.I)
_NEXT_LINK = re.compile(r'<link[^>]+rel=["\']next["\'][^>]+href=["\']([^"\']+)["\']', re.I)
_NEXT_LINK_ALT = re.compile(r'<a[^>]+rel=["\']next["\'][^>]+href=["\']([^"\']+)["\']', re.I)

from harvest.junk_listings import junk_url_reason

_SITE_ALLOWED_HOSTS: dict[str, tuple[str, ...]] = {
    "startselect": ("startselect.com",),
    "cdkeys": ("cjs-cdkeys.com", "cdkeys.com"),
    "instant_gaming": ("instant-gaming.com",),
    "mmoga": ("mmoga.com",),
    "seagm": ("seagm.com",),
    "offgamers": ("offgamers.com",),
    "hrk": ("hrkgame.com",),
    "difmark": ("difmark.com",),
    "playasia": ("play-asia.com",),
    "recharge": ("recharge.com",),
    "nuuvem": ("nuuvem.com",),
}

_SITE_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "instant_gaming": [_IG_BUY],
    "mmoga": [_MMOGA],
    "nuuvem": [_NUUVEM_P],
    "playasia": [_PLAYASIA, _PLAYASIA_PATH],
    "recharge": [_RECHARGE],
    "offgamers": [_JSON_LD_URL, _OFFG],
    "startselect": [_STARTSELECT, _STARTSELECT_GB, _HREF_PRODUCT, _JSON_LD_URL],
    "cdkeys": [_CJS_HTML, _CDKEYS_HTML, _HREF_PRODUCT, _JSON_LD_URL],
    "seagm": [_SEAGM, _HREF_PRODUCT],
    "hrk": [_HRK_HTML, _HREF_PRODUCT, _JSON_LD_URL],
    "difmark": [_DIFMARK, _HREF_PRODUCT, _JSON_LD_URL],
}


def _enum_virtual_ms() -> int:
    return int(os.environ.get("CHROME_ENUM_VIRTUAL_MS", "45000"))


def _enum_timeout() -> float:
    return float(os.environ.get("CHROME_ENUM_TIMEOUT", "150"))


def _paginated_seeds(site_id: str, seed: str, *, max_pages: int) -> list[str]:
    plan = _SITE_PLANS.get(site_id, {})
    mode = plan.get("paginate")
    if not mode:
        return [seed]
    urls = [seed]
    for page in range(2, max_pages + 1):
        if mode == "query_page":
            sep = "&" if "?" in seed else "?"
            urls.append(f"{seed}{sep}page={page}")
        elif mode == "query_p":
            sep = "&" if "?" in seed else "?"
            urls.append(f"{seed}{sep}p={page}")
        elif mode == "ig_page":
            sep = "&" if "?" in seed else "?"
            urls.append(f"{seed}{sep}page={page}")
        elif mode == "path_page":
            base = seed.rstrip("/")
            urls.append(f"{base}/page/{page}")
        elif mode == "playasia_page":
            sep = "&" if "?" in seed else "?"
            urls.append(f"{seed}{sep}page={page}")
    return urls


def _safe_float(raw: str) -> float | None:
    s = (raw or "").strip().replace(",", ".")
    if not s or s == ".":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _is_junk_url(url: str, *, site_id: str | None = None) -> bool:
    return junk_url_reason(url, site_id=site_id) is not None


def _title_from_url(url: str) -> str:
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    slug = slug.split("?")[0].replace(".html", "").replace("-", " ")
    return slug[:300] or url


def _dedupe_append(
    out: dict[str, str], url: str, title: str, base: str, *, site_id: str | None = None
) -> None:
    if not url or not title:
        return
    if url.startswith("/"):
        url = urljoin(base, url)
    if _is_junk_url(url, site_id=site_id):
        return
    if url in out:
        return
    out[url] = title.strip()[:300]


def _parse_chrome_cards(
    html: str, base: str, out: dict[str, str], limit: int, *, site_id: str | None = None
) -> int:
    added = 0
    for m in _TITLE_PRICE.finditer(html or ""):
        if len(out) >= limit:
            break
        title, price = m.group(1), m.group(2)
        if title and _safe_float(price) is not None:
            key = title.lower()
            if key not in {v.lower() for v in out.values()}:
                fake_url = f"{base}#title-{len(out)}-{title[:40]}"
                _dedupe_append(out, fake_url, title, base, site_id=site_id)
                added += 1
    for href, price in _CARD_LINK.findall(html or ""):
        if len(out) >= limit:
            break
        if _safe_float(price) is None:
            continue
        if site_id and not _host_allowed(site_id, href if href.startswith("http") else urljoin(base, href)):
            continue
        _dedupe_append(out, href, _title_from_url(href), base, site_id=site_id)
        added += 1
    return added


def _host_allowed(site_id: str, url: str) -> bool:
    hosts = _SITE_ALLOWED_HOSTS.get(site_id.lower())
    if not hosts:
        return True
    netloc = (urlparse(url).netloc or "").lower().replace("www.", "")
    return any(h in netloc for h in hosts)


def _extract_site_links(site_id: str, html: str, base: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    patterns = list(_SITE_PATTERNS.get(site_id, []))
    extra = [_HREF_PRODUCT, _IG_BUY]
    if site_id not in ("cdkeys", "startselect"):
        extra.append(_JSON_LD_URL)
    patterns.extend(extra)
    seen: set[str] = set()
    for pat in patterns:
        for raw in pat.findall(html or ""):
            url = raw if raw.startswith("http") else urljoin(base, raw)
            if site_id == "startselect" and not _startselect_is_product_url(url):
                continue
            if url in seen or not _host_allowed(site_id, url):
                continue
            if _is_junk_url(url, site_id=site_id):
                continue
            seen.add(url)
            pairs.append((url, _title_from_url(url)))
    if site_id == "cdkeys":
        for raw in _JSON_LD_URL.findall(html or ""):
            if not _host_allowed(site_id, raw):
                continue
            if raw in seen or _is_junk_url(raw, site_id=site_id):
                continue
            seen.add(raw)
            pairs.append((raw, _title_from_url(raw)))
    return pairs


def _enumerate_driffle_style(base_api: str, target: int, out: dict[str, str]) -> None:
    from crossref import get_json

    uid = str(uuid.uuid4())
    page = 1
    while len(out) < target and page < 40:
        url = f"{base_api}&page={page}&limit=50&uId={uid}" if "?" in base_api else f"{base_api}?page={page}&limit=50"
        try:
            j = get_json(url)
        except Exception:
            break
        products = j.get("products") or j.get("data") or []
        if not products:
            break
        for p in products:
            if len(out) >= target:
                return
            title = p.get("title") or p.get("name")
            slug = p.get("slug") or p.get("url")
            if not title or not slug:
                continue
            if slug.startswith("http"):
                prod_url = slug
            else:
                prod_url = f"https://www.driffle.com/product/{slug}"
            _dedupe_append(out, prod_url, title, prod_url)
        page += 1


def _enumerate_offgamers_json(target: int, out: dict[str, str], *, region: str = "gb") -> None:
    """OffGamers listing pages are Vue SPA shells; product index is public JSON."""
    from crossref import http_get

    try:
        raw = http_get("https://assets.offgamers.com/offer/categories.json?v=2", timeout=90).decode(
            "utf-8", "ignore"
        )
        catalog = json.loads(raw)
    except Exception:
        return
    base_site = "https://www.offgamers.com"
    slug_re = re.compile(r"^[a-z0-9][a-z0-9\-]*$")
    for slug, meta in catalog.items():
        if len(out) >= target:
            return
        if not slug_re.match(slug) or not isinstance(meta, dict):
            continue
        titles = meta.get("marketing_title")
        if not isinstance(titles, dict):
            continue
        title = (titles.get("en") or "").strip() or slug.replace("-", " ")
        url = f"{base_site}/{region}/{slug}"
        _dedupe_append(out, url, title, base_site, site_id="offgamers")


def _enumerate_shopify(base: str, target: int, out: dict[str, str]) -> None:
    from crossref import http_get

    page = 1
    while len(out) < target and page < 30:
        url = f"{base.rstrip('/')}/products.json?limit=250&page={page}"
        try:
            raw = http_get(url, timeout=45).decode("utf-8", "ignore")
            j = json.loads(raw)
        except Exception:
            break
        products = j.get("products") or []
        if not products:
            break
        for p in products:
            if len(out) >= target:
                return
            title = p.get("title")
            handle = p.get("handle")
            if title and handle:
                _dedupe_append(out, f"{base.rstrip('/')}/products/{handle}", title, base)
        page += 1


_MAX_PAGES_PER_SEED: dict[str, int] = {
    "instant_gaming": 30,
    "mmoga": 40,
    "playasia": 25,
    "nuuvem": 25,
    "cdkeys": 45,
    "startselect": 20,
    "seagm": 20,
    "offgamers": 20,
    "hrk": 20,
    "difmark": 20,
}
_DEFAULT_MAX_PAGES = 18


def _html_looks_blocked(html: str) -> bool:
    if not html or html.startswith("__ERR"):
        return True
    m = re.search(r"<title[^>]*>([^<]+)", html, re.I)
    title = (m.group(1) if m else "").lower()
    blob = (html or "")[:8000].lower()
    if "just a moment" in blob or "attention required" in blob:
        return True
    if "access denied" in title or "error 403" in blob[:3000]:
        return True
    if "404" in title or "not found" in title or "page not found" in title:
        return True
    if "not available in your region" in blob:
        return True
    return False


def _playasia_search_base(seed: str) -> str:
    base = seed.split("?", 1)[0].rstrip("/")
    return re.sub(r"/\d{2}/\d+$", "", base)


def _seed_page_url(site_id: str, seed: str, page: int) -> str:
    sid = site_id.lower()
    if sid == "playasia":
        stem = seed.split("?", 1)[0].rstrip("/")
        stem = re.sub(r"/30/\d+$", "", stem)
        if "/search/" in seed:
            return f"{_playasia_search_base(seed)}/30/{max(1, page)}"
        if page <= 1:
            return stem
        return f"{stem}/30/{page}"
    if page <= 1:
        return seed
    if sid == "nuuvem":
        return f"{seed.rstrip('/')}/page/{page}"
    if sid == "mmoga":
        base = seed.rstrip("/")
        return f"{base}/{page}/" if page > 1 else seed
    if sid == "hrk" and "/products/" in seed:
        sep = "&" if "?" in seed else "?"
        return f"{seed}{sep}page={page}" if page > 1 else seed
    parsed = urlparse(seed)
    host = (parsed.netloc or "").lower()
    if sid == "cdkeys" and "cjs-cdkeys" in host and "all-products" in parsed.path.lower():
        path = parsed.path.rstrip("/") + "/"
        sort_vals = parse_qs(parsed.query).get("sort") or ["newest"]
        sort = sort_vals[0]
        if page <= 1:
            return urlunparse(parsed._replace(path=path, query=urlencode({"sort": sort})))
        return urlunparse(
            parsed._replace(
                path=path,
                query=urlencode({"page": str(page), "sort": sort}),
            )
        )
    qs = parse_qs(parsed.query, keep_blank_values=True)
    if sid == "cdkeys" and "cjs-cdkeys" in host:
        page_key = "page"
    elif sid == "cdkeys":
        page_key = "p"
    else:
        page_key = "page"
    qs[page_key] = [str(page)]
    return urlunparse(parsed._replace(query=urlencode(qs, doseq=True)))


def _enumerate_chrome_urls(site_id: str, seed_urls: list[str], target: int, out: dict[str, str]) -> None:
    max_pages = _MAX_PAGES_PER_SEED.get(site_id.lower(), _DEFAULT_MAX_PAGES)
    for seed in seed_urls:
        if len(out) >= target:
            return
        base = f"{urlparse(seed).scheme}://{urlparse(seed).netloc}"
        empty_streak = 0
        for page in range(1, max_pages + 1):
            if len(out) >= target:
                return
            fetch_url = _seed_page_url(site_id, seed, page)
            before = len(out)
            html = chrome_fetch(
                fetch_url,
                virtual_time_ms=_enum_virtual_ms(),
                timeout=_enum_timeout(),
            )
            if _html_looks_blocked(html):
                empty_streak += 1
                if empty_streak >= 2:
                    break
                continue
            for url, title in _extract_site_links(site_id, html, base):
                if len(out) >= target:
                    return
                _dedupe_append(out, url, title, base, site_id=site_id)
            _parse_chrome_cards(html, base, out, target, site_id=site_id)
            if len(out) == before:
                empty_streak += 1
                if empty_streak >= 2:
                    break
            else:
                empty_streak = 0


def _startselect_path_tail(url: str) -> list[str]:
    parts = [p for p in urlparse(url).path.split("/") if p]
    if not parts or parts[0].lower() != "gb-en":
        return []
    return parts[1:]


def _startselect_is_product_url(url: str) -> bool:
    low = url.lower()
    if "/product/" in low:
        return True
    tail = _startselect_path_tail(url)
    if not tail or tail[0] in _STARTSELECT_SKIP_SEG:
        return False
    return tail[-1].isdigit()


def _startselect_is_crawl_url(url: str) -> bool:
    if _startselect_is_product_url(url):
        return False
    norm = url.split("?", 1)[0].rstrip("/").lower()
    if norm.endswith("/gb-en"):
        return True
    tail = _startselect_path_tail(url)
    if not tail or tail[0] in _STARTSELECT_SKIP_SEG:
        return False
    return tail[0] in {
        "digital-games",
        "playstation",
        "xbox-games",
        "xbox",
        "switch",
        "switch-2",
        "gift-cards",
        "game-points",
        "nintendo",
    }


def _enumerate_startselect_bfs(seed_urls: list[str], target: int, out: dict[str, str]) -> None:
    """Crawl gb-en category pages; collect deep product paths."""
    queue: list[str] = []
    seen_pages: set[str] = set()
    for seed in seed_urls:
        norm = seed.rstrip("/")
        if "gb-en" in norm.lower() and norm not in seen_pages:
            seen_pages.add(norm)
            queue.append(norm)
    max_pages = 160
    fetches = 0
    while queue and len(out) < target and fetches < max_pages:
        page_url = queue.pop(0)
        base = f"{urlparse(page_url).scheme}://{urlparse(page_url).netloc}"
        hub_pages = [page_url]
        if _startselect_is_crawl_url(page_url):
            hub_pages.extend(f"{page_url.rstrip('/')}?page={p}" for p in range(2, 12))
        for fetch_url in hub_pages:
            if len(out) >= target or fetches >= max_pages:
                break
            html = chrome_fetch(
                fetch_url,
                virtual_time_ms=_enum_virtual_ms(),
                timeout=_enum_timeout(),
            )
            fetches += 1
            if _html_looks_blocked(html):
                continue
            for raw in _STARTSELECT_HUB.findall(html or ""):
                url = raw.split("#", 1)[0].rstrip("/")
                if url not in seen_pages and _startselect_is_crawl_url(url):
                    seen_pages.add(url)
                    queue.append(url)
            for raw in _STARTSELECT_GB.findall(html or ""):
                url = raw if raw.startswith("http") else urljoin(base, raw)
                url = url.split("#", 1)[0].rstrip("/")
                if _is_junk_url(url, site_id="startselect"):
                    continue
                if _startselect_is_product_url(url):
                    _dedupe_append(out, url, _title_from_url(url), base, site_id="startselect")
                elif _startselect_is_crawl_url(url):
                    if url not in seen_pages:
                        seen_pages.add(url)
                        queue.append(url)
            for url, title in _extract_site_links("startselect", html, base):
                if _startselect_is_product_url(url) or "/product/" in url.lower():
                    _dedupe_append(out, url, title, base, site_id="startselect")
            _parse_chrome_cards(html, base, out, target, site_id="startselect")


# Per-site configs: priority URLs first (pre-orders / new / trending)
_SITE_PLANS: dict[str, dict] = {
    "startselect": {
        "chrome_seeds": [
            "https://startselect.com/gb-en",
            "https://startselect.com/gb-en/digital-games",
            "https://startselect.com/gb-en/playstation",
            "https://startselect.com/gb-en/xbox-games",
            "https://startselect.com/gb-en/switch",
            "https://startselect.com/gb-en/switch-2",
            "https://startselect.com/gb-en/gift-cards",
            "https://startselect.com/gb-en/game-points",
        ],
    },
    "cdkeys": {
        "chrome_seeds": [
            "https://www.cjs-cdkeys.com/categories/All-Products/?sort=newest",
        ],
    },
    "instant_gaming": {
        "chrome_seeds": [
            "https://www.instant-gaming.com/en/search/?sort_by=release_date_dt",
            "https://www.instant-gaming.com/en/search/?sort_by=sales",
            "https://www.instant-gaming.com/en/search/?sort_by=discount",
            "https://www.instant-gaming.com/en/search/?sort_by=price.asc",
            "https://www.instant-gaming.com/en/pc/steam/",
            "https://www.instant-gaming.com/en/pc/epic-games/",
            "https://www.instant-gaming.com/en/playstation/playstation-5/",
            "https://www.instant-gaming.com/en/xbox/xbox-series-x-s/",
            "https://www.instant-gaming.com/en/nintendo-switch-2/",
            "https://www.instant-gaming.com/en/pc/battle-net/",
        ],
    },
    "mmoga": {
        "chrome_seeds": [
            "https://www.mmoga.com/Steam-Games/",
            "https://www.mmoga.com/Preorder-Games/",
            "https://www.mmoga.com/Popular-Products.html",
            "https://www.mmoga.com/Xbox-Series-X-Games/",
            "https://www.mmoga.com/Playstation-5-Games/",
            "https://www.mmoga.com/Nintendo-Switch-Games/",
        ],
    },
    "seagm": {
        "chrome_seeds": [
            "https://www.seagm.com/en-gb/gift-card",
            "https://www.seagm.com/en-gb/cd-key",
            "https://www.seagm.com/en-gb/steam",
            "https://www.seagm.com/en-gb/playstation-network-psn",
            "https://www.seagm.com/en-gb/xbox-live-gift-card",
            "https://www.seagm.com/en-gb/nintendo-eshop",
            "https://www.seagm.com/en-gb/game-currency",
            "https://www.seagm.com/en-us/cd-key",
        ],
    },
    "offgamers": {
        "chrome_seeds": [
            "https://www.offgamers.com/gb/game-cards",
            "https://www.offgamers.com/gb/pre-order",
            "https://www.offgamers.com/gb/game-cards/steam-wallet-code",
            "https://www.offgamers.com/gb/game-cards/playstation-network",
            "https://www.offgamers.com/gb/catalog",
        ],
    },
    "hrk": {
        "chrome_seeds": [
            "https://www.hrkgame.com/en/products/trending",
            "https://www.hrkgame.com/en/products/new",
            "https://www.hrkgame.com/en/products/bestsellers",
            "https://www.hrkgame.com/en/products/all",
        ],
    },
    "difmark": {
        "chrome_seeds": [
            "https://difmark.com/en/digital/cd-keys",
            "https://difmark.com/en/digital/game-accounts",
            "https://difmark.com/digital/cd-keys",
        ],
    },
    "playasia": {
        "chrome_seeds": [
            "https://www.play-asia.com/en/games/best_sellers/14/712nt",
            "https://www.play-asia.com/en/games/pre-order_games/14/712u3",
            "https://www.play-asia.com/en/games/nintendo_switch_2/14/71307",
            "https://www.play-asia.com/en/games/xbox/14/711td",
            "https://www.play-asia.com/search/PC%20download",
            "https://www.play-asia.com/search/digital%20download",
            "https://www.play-asia.com/search/playstation%205%20digital",
        ],
    },
    "recharge": {
        "chrome_seeds": [
            "https://www.recharge.com/en/gb/gaming",
            "https://www.recharge.com/en/gb/entertainment",
            "https://www.recharge.com/en/gb/payment-cards",
        ],
    },
    "nuuvem": {
        "chrome_seeds": [
            "https://www.nuuvem.com/br-en/catalog/preorder",
            "https://www.nuuvem.com/br-en/catalog/featured",
            "https://www.nuuvem.com/br-en/catalog/promo",
            "https://www.nuuvem.com/br-en/catalog/all",
            "https://www.nuuvem.com/br-en/catalog/pc",
        ],
    },
}


def enumerate_shop(
    site_id: str, target: int = 500, *, existing: dict[str, str] | None = None
) -> dict[str, str]:
    """Return mapping canonical product URL -> title (merged with *existing*, capped at *target*)."""
    sid = site_id.lower()
    plan = _SITE_PLANS.get(sid, {})
    out: dict[str, str] = dict(existing or {})
    if len(out) >= target:
        return dict(list(out.items())[:target])
    seeds = plan.get("chrome_seeds") or []
    if sid == "startselect":
        _enumerate_startselect_bfs(seeds, target, out)
    if sid == "offgamers" and len(out) < target:
        _enumerate_offgamers_json(target, out)
    if len(out) < target:
        _enumerate_chrome_urls(sid, seeds, target, out)
    if len(out) < target and plan.get("shopify_base"):
        _enumerate_shopify(plan["shopify_base"], target, out)
    return dict(list(out.items())[:target])