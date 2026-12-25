"""Cross-reference catalog products across stores and record
price-sorted (cheapest-first, in RUB) purchase links in each product.json."""
import datetime
import html
import io, sys, json, re, ssl, time, urllib.request, urllib.parse
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from catalog_fields import primary_listing
from paths import data_file, ensure_catalog_layout, ensure_layout, iter_product_json_files, log_file

ensure_layout()
ensure_catalog_layout()
import os


def _resume_file() -> Path:
    return data_file(os.environ.get("CROSSREF_RESUME_FILE", "crossref_resume.json"))


PROGRESS_LOG = log_file("crossref_progress.log")
LOCK_FILE = data_file("crossref.lock")


def _state_dir() -> Path:
    return _resume_file().parent


def _pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if h:
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        return False
    except Exception:
        return False


def _ensure_single_crossref() -> None:
    import os

    _state_dir().mkdir(parents=True, exist_ok=True)
    my_pid = os.getpid()
    if LOCK_FILE.exists():
        try:
            other = int(LOCK_FILE.read_text(encoding="utf-8").strip())
        except Exception:
            other = 0
        if other and other != my_pid and _pid_running(other):
            raise SystemExit(
                f"Another crossref is already running (pid {other}). "
                f"Stop it before starting a second run."
            )
    LOCK_FILE.write_text(str(my_pid), encoding="utf-8")


def _release_crossref_lock() -> None:
    import os

    try:
        if LOCK_FILE.exists() and LOCK_FILE.read_text(encoding="utf-8").strip() == str(
            os.getpid()
        ):
            LOCK_FILE.unlink()
    except Exception:
        pass

ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      "Accept-Language": "en-US,en;q=0.9"}

# ---------------- FX to RUB (cached, live) ----------------
_FX = None
def fx_rates():
    global _FX
    if _FX:
        return _FX
    rates = {"USD": 1.0, "RUB": 82.82}
    try:
        req = urllib.request.Request("https://open.er-api.com/v6/latest/USD", headers=UA)
        r = urllib.request.urlopen(req, timeout=30, context=ctx)
        d = json.loads(r.read().decode("utf-8", "ignore"))
        rates.update(d.get("rates") or {})
        rates["USD"] = 1.0
    except Exception:
        pass
    _FX = rates
    return rates


def to_ngn_fx(amount, currency):
    if amount is None:
        return None
    rates = fx_rates()
    cur = (currency or "USD").upper()
    if cur not in rates or "NGN" not in rates:
        return None
    usd = amount / rates[cur] if cur != "USD" else amount
    return round(usd * rates["NGN"], 2)


def enrich_purchase_link(link):
    from brand_ngn_prices import lookup_official_ngn

    pn = link.get("price_native")
    cur = link.get("currency")
    if pn is not None and cur:
        ngn = to_ngn_fx(pn, cur)
        if ngn is not None:
            link["price_ngn_fx"] = ngn
    off = lookup_official_ngn(link.get("name") or "")
    if off:
        link["price_ngn_official"] = off["ngn"]
        link["ngn_official_source"] = off["source"]
    return link


def to_rub(amount, currency):
    """Convert an amount in `currency` to RUB using live FX. Returns None if unknown."""
    if amount is None:
        return None
    rates = fx_rates()
    cur = (currency or "USD").upper()
    if cur == "RUB":
        return round(amount, 2)
    if cur not in rates or "RUB" not in rates:
        return None
    usd = amount / rates[cur]          # amount -> USD
    return round(usd * rates["RUB"], 2)  # USD -> RUB


def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    return r.read()


def get_json(url, timeout=30):
    return json.loads(http_get(url, timeout).decode("utf-8", "ignore"))


# ---------------- Store adapters ----------------
def steam_search(query):
    """Steam official store — JSON API. Returns [{store,name,url,price_rub,price_native,currency}]."""
    out = []
    try:
        j = get_json("https://store.steampowered.com/api/storesearch/?term="
                     + urllib.parse.quote(query) + "&cc=us&l=en")
        for it in j.get("items", [])[:4]:
            appid = it.get("id")
            name = it.get("name")
            url = f"https://store.steampowered.com/app/{appid}"
            price = None
            try:
                d = get_json(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=us&filters=price_overview")
                po = d.get(str(appid), {}).get("data", {}).get("price_overview")
                if po and po.get("final") is not None:
                    price = round(po["final"] / 100.0, 2)
            except Exception:
                pass
            if price is not None:
                out.append({"store": "Steam", "name": name, "url": url,
                            "price_native": price, "currency": "USD",
                            "price_rub": to_rub(price, "USD")})
    except Exception as e:
        print(f"  [steam] ERR {repr(e)[:90]}")
    return out


def royalcdkeys_search(query):
    """RoyalCDKeys (Shopify) — public /search/suggest.json API."""
    try:
        url = ("https://royalcdkeys.com/search/suggest.json?q=" + urllib.parse.quote(query)
               + "&resources[type]=product&resources[limit]=20")
        j = get_json(url)
        out = []
        for p in (j.get("resources", {}).get("results", {}).get("products") or []):
            title = p.get("title")
            price = p.get("price")
            purl = p.get("url")
            if not title or price is None or not purl:
                continue
            try:
                price = float(price)
            except Exception:
                continue
            full = "https://royalcdkeys.com" + purl if purl.startswith("/") else purl
            out.append({"store": "RoyalCDKeys", "name": title, "url": full,
                        "price_native": price, "currency": "EUR",
                        "price_rub": to_rub(price, "EUR")})
        return out
    except Exception as e:
        print(f"  [royalcdkeys] ERR {repr(e)[:90]}")
        return []


def _driffle_search(query):
    """Driffle — JSON catalog API. Returns normalized hits."""
    import uuid
    try:
        uid = str(uuid.uuid4())
        url = ("https://api.driffle.com/public/catalog/v2/products?phrase="
               + urllib.parse.quote(query) + f"&uId={uid}&page=1&limit=20")
        j = get_json(url)
        out = []
        for p in j.get("products", []):
            title = p.get("title") or ""
            price = p.get("price")
            slug = p.get("slug")
            if not title or price is None or not slug:
                continue
            try:
                price = float(price)
            except Exception:
                continue
            out.append({"store": "Driffle", "name": title,
                        "url": f"https://www.driffle.com/product/{slug}",
                        "price_native": price, "currency": "EUR",
                        "price_rub": to_rub(price, "EUR")})
        return out
    except Exception as e:
        print(f"  [driffle] ERR {repr(e)[:90]}")
        return []


def _kinguin_search(query):
    """Kinguin — search API (requires headless Chrome to pass Akamai)."""
    from headless import chrome_fetch
    try:
        url = ("https://www.kinguin.net/services/library/api/v1/products/search?phrase="
               + urllib.parse.quote(query) + "&size=10&page=0&sort=bestseller.total,DESC")
        h = chrome_fetch(url, virtual_time_ms=9000, timeout=45)
        if not h or h.startswith("__ERR__"):
            return []
        m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
        j = json.loads(m.group(1) if m else h)
        out = []
        for p in (j.get("_embedded", {}).get("products") or []):
            pr = p.get("price") or {}
            lowest = pr.get("lowestOffer")
            if lowest is None or lowest >= 1000000:
                continue  # unavailable / out of stock
            name = p.get("name") or ""
            urlkey = (p.get("attributes") or {}).get("urlKey") or ""
            extid = p.get("externalId") or ""
            eur = lowest / 100.0
            out.append({"store": "Kinguin", "name": name,
                        "url": f"https://www.kinguin.net/category/{extid}/{urlkey}",
                        "price_native": eur, "currency": "EUR",
                        "price_rub": to_rub(eur, "EUR")})
        return out
    except Exception as e:
        print(f"  [kinguin] ERR {repr(e)[:90]}")
        return []


def _gamivo_search(query):
    """GAMIVO — headless-Chrome rendered search (names/URLs in DOM, minPrice in SSR JSON)."""
    from headless import chrome_fetch
    try:
        h = chrome_fetch("https://www.gamivo.com/search/" + urllib.parse.quote(query),
                         virtual_time_ms=20000, timeout=60)
        if not h or h.startswith("__ERR__"):
            return []
        names = re.findall(r'<h2[^>]*data-page-nav-exclude[^>]*>([^<]+)</h2>', h)
        slugs = re.findall(r'class="overlay-link"[^>]*href="/product/([a-z0-9\-]+)"', h)
        prices = re.findall(r'"minPrice":([\d.]+)', h)
        out = []
        for i in range(min(len(names), len(slugs), len(prices))):
            p = float(prices[i])
            if p <= 0:
                continue
            out.append({"store": "GAMIVO", "name": names[i].strip(),
                        "url": f"https://www.gamivo.com/product/{slugs[i]}",
                        "price_native": p, "currency": "EUR",
                        "price_rub": to_rub(p, "EUR")})
        return out
    except Exception as e:
        print(f"  [gamivo] ERR {repr(e)[:90]}")
        return []


def _k4g_search(query):
    """K4G — headless-Chrome rendered search (SSR product cards)."""
    from headless import chrome_fetch
    try:
        h = chrome_fetch("https://www.k4g.com/store/games?query=" + urllib.parse.quote(query),
                         virtual_time_ms=25000, timeout=60)
        if not h or h.startswith("__ERR__"):
            return []
        names = re.findall(r'<div class="CardCover_coverWrapper__[^"]*" title="([^"]+)"', h)
        slugs = list(dict.fromkeys(re.findall(r'href="/product/([a-zA-Z0-9\-]+)"', h)))
        prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£|EUR|USD|GBP)', h)
        out = []
        for i in range(min(len(names), len(slugs), len(prices))):
            p = float(prices[i].replace(',', '.'))
            out.append({"store": "K4G", "name": names[i],
                        "url": f"https://www.k4g.com/product/{slugs[i]}",
                        "price_native": p, "currency": "EUR",
                        "price_rub": to_rub(p, "EUR")})
        return out
    except Exception as e:
        print(f"  [k4g] ERR {repr(e)[:90]}")
        return []


_EF_MEILI_KEY = "7df4d638780c9b9369fc1de78a2154f21652f6c39e8b0a906e997f99dc68b6e7"


def _electronicfirst_search(query):
    """Electronic First — Meilisearch search API (returns name, slug, multi-currency prices)."""
    try:
        url = ("https://msearch.electronicfirst.com/indexes/products/search?q="
               + urllib.parse.quote(query) + "&limit=20&attributesToRetrieve=*")
        req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"],
                                                   "Authorization": "Bearer " + _EF_MEILI_KEY})
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        j = json.loads(r.read().decode("utf-8", "ignore"))
        out = []
        for p in (j.get("hits") or []):
            name = (p.get("titles") or {}).get("en")
            slug = p.get("slug")
            eur = ((p.get("prices") or {}).get("EUR") or {}).get("price")
            if not name or not slug or eur is None:
                continue
            out.append({"store": "ElectronicFirst", "name": name,
                        "url": f"https://www.electronicfirst.com/{slug}",
                        "price_native": eur, "currency": "EUR",
                        "price_rub": to_rub(eur, "EUR")})
        return out
    except Exception as e:
        print(f"  [electronicfirst] ERR {repr(e)[:90]}")
        return []


def _ggdeals_search(query):
    """GG.deals — price aggregator; search results are server-rendered with cheapest price."""
    from headless import chrome_fetch
    try:
        h = chrome_fetch("https://gg.deals/games/?title=" + urllib.parse.quote(query),
                         virtual_time_ms=25000, timeout=60)
        if not h or h.startswith("__ERR__"):
            return []
        cards = re.findall(r'<a class="main-image" href="/game/([a-z0-9\-]+)/".*?<a class="title-inner"[^>]*>([^<]+)</a>.*?Current price: </span>([\d,]+)€', h, re.S)
        out = []
        for slug, name, price in cards:
            p = float(price.replace(",", "."))
            out.append({"store": "GG.deals", "name": name,
                        "url": f"https://gg.deals/game/{slug}/",
                        "price_native": p, "currency": "EUR",
                        "price_rub": to_rub(p, "EUR")})
        return out
    except Exception as e:
        print(f"  [ggdeals] ERR {repr(e)[:90]}")
        return []


def _loaded_search(query):
    """Loaded.com — Algolia instant search results are SSR'd in the DOM (no API key needed)."""
    from headless import chrome_fetch
    try:
        h = ""
        for vt in (50000, 70000):
            h = chrome_fetch("https://www.loaded.com/search?q=" + urllib.parse.quote(query),
                             virtual_time_ms=vt, timeout=120)
            if h and not h.startswith("__ERR__") and "ais-InfiniteHits-item" in h:
                break
        if not h or h.startswith("__ERR__"):
            return []
        out = []
        for block in re.findall(r'class="ais-InfiniteHits-item">(.*?)</li>', h, re.S):
            name_m = re.search(r'data-name="([^"]+)"', block)
            price_m = re.search(r'data-raw-price="([\d.]+)"', block)
            photo = re.search(r'class="product photo[^"]*"[^>]*>(.*)', block, re.S)
            sub = photo.group(1) if photo else block
            url_m = re.search(r'href="(https://www\.loaded\.com/[^"]+)"', sub, re.S)
            if not url_m:
                url_m = re.search(r'href="(https://www\.loaded\.com/[^"]+)"', block)
            if not name_m or not price_m or not url_m:
                continue
            p = float(price_m.group(1))
            out.append({
                "store": "Loaded",
                "name": html.unescape(name_m.group(1)).strip(),
                "url": url_m.group(1),
                "price_native": p,
                "currency": "EUR",
                "price_rub": to_rub(p, "EUR"),
            })
        return out
    except Exception as e:
        print(f"  [loaded] ERR {repr(e)[:90]}")
        return []


def _g2a_search(query):
    """G2A — headless search page; product cards use h3 titles + USD prices in the rendered DOM."""
    from headless import chrome_fetch
    try:
        h = ""
        for vt in (45000, 60000):
            h = chrome_fetch("https://www.g2a.com/search?query=" + urllib.parse.quote(query),
                             virtual_time_ms=vt, timeout=120)
            if h and not h.startswith("__ERR__") and 'font-bold text-3xl line-clamp-1' in h:
                break
        if not h or h.startswith("__ERR__"):
            return []
        titles = [
            html.unescape(x.strip())
            for x in re.findall(r'<h3 class="font-bold text-3xl line-clamp-1">([^<]+)</h3>', h)
        ]
        urls = re.findall(r'href="(https://www\.g2a\.com/[^"]+-i\d+)"', h)
        if not urls:
            urls = [
                "https://www.g2a.com" + path
                for path in re.findall(r'href="(/[^"]+-i\d+)"', h)
            ]
        out = []
        for i, title in enumerate(titles):
            if i >= len(urls):
                break
            part = re.split(r'<h3 class="font-bold text-3xl line-clamp-1">', h)[i + 1]
            prices = re.findall(r'>\s*([\d][\d,]*\.[\d]{2})\s*<', part[:12000])
            if not prices:
                continue
            p = float(prices[0].replace(",", ""))
            out.append({
                "store": "G2A",
                "name": title,
                "url": urls[i],
                "price_native": p,
                "currency": "USD",
                "price_rub": to_rub(p, "USD"),
            })
        return out
    except Exception as e:
        print(f"  [g2a] ERR {repr(e)[:90]}")
        return []


def _gameflip_search(query):
    """Gameflip — shop search listings (marketplace items)."""
    from adapters.gameflip_adapter import gameflip_fetch_listings
    try:
        url = "https://gameflip.com/shop?query=" + urllib.parse.quote(query)
        out = []
        for row in gameflip_fetch_listings(url):
            out.append({
                "store": "Gameflip",
                "name": row["name"],
                "url": row["url"],
                "price_native": row["price_native"],
                "currency": row["currency"],
                "price_rub": to_rub(row["price_native"], row["currency"]),
            })
        return out
    except Exception as e:
        print(f"  [gameflip] ERR {repr(e)[:90]}")
        return []


def _rockstar_search(query):
    from adapters.rockstar_adapter import rockstar_search
    try:
        return rockstar_search(query)
    except Exception as e:
        print(f"  [rockstar] ERR {repr(e)[:90]}")
        return []


_SEARCH_CACHE = {}


def _cached_store_hits(store, fn, query):
    k = (store, (query or "").strip().lower())
    if k not in _SEARCH_CACHE:
        _SEARCH_CACHE[k] = fn(query)
    return _SEARCH_CACHE[k]


_BASE_STORE_SEARCHERS = [
    ("Steam", steam_search),
    ("Driffle", _driffle_search),
    ("Loaded", _loaded_search),
    ("G2A", _g2a_search),
    ("Kinguin", _kinguin_search),
    ("GAMIVO", _gamivo_search),
    ("K4G", _k4g_search),
    ("RoyalCDKeys", royalcdkeys_search),
    ("ElectronicFirst", _electronicfirst_search),
    ("GG.deals", _ggdeals_search),
    ("Gameflip", _gameflip_search),
    ("Rockstar", _rockstar_search),
]

_extra_shop_searchers: list | None = None


def store_searchers():
    """Lazy list (avoids circular import with adapters.shop_crossref)."""
    global _extra_shop_searchers
    if _extra_shop_searchers is None:
        from adapters.shop_crossref import all_shop_searchers

        _extra_shop_searchers = all_shop_searchers()
    base = list(_BASE_STORE_SEARCHERS)
    if os.environ.get("CROSSREF_FAST") == "1":
        base = [pair for pair in base if pair[0] != "Kinguin"]
    if os.environ.get("CROSSREF_SKIP_CHROME_SHOPS") == "1":
        return base
    return base + _extra_shop_searchers


# Back-compat name for scripts that import STORE_SEARCHERS after crossref loads
STORE_SEARCHERS = _BASE_STORE_SEARCHERS


STOPWORDS = {"the", "a", "an", "of", "and", "for", "in", "on", "with", "key", "digital",
             "edition", "steam", "pc", "global", "europe", "usa", "us", "xbox", "playstation",
             "ps4", "ps5", "series", "one", "switch", "nintendo", "game", "games", "version",
             "pre", "purchase", "purchase", "standard", "deluxe", "ultimate", "premium", "gold"}


def _tokens(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower())
            if w not in STOPWORDS and len(w) > 1]


def match_score(title, query):
    qt = set(_tokens(query))
    tt = set(_tokens(title))
    if not qt:
        return 1.0
    return len(qt & tt) / len(qt)


def crossref_query(doc, query=None):
    from region_extract import crossref_region_token

    query = query or doc.get("game") or doc.get("base_title") or doc.get("name_ru") or doc.get("name")
    tok = crossref_region_token(doc)
    if tok and tok.lower() not in (query or "").lower():
        query = f"{query} {tok}".strip()
    plat = doc.get("platform") or ""
    if plat and plat.lower() not in (query or "").lower():
        query = f"{query} {plat}".strip()
    return query


def crossref_product(doc, query=None):
    from region_extract import region_compatible

    query = crossref_query(doc, query)
    links = []
    store, src_url, src_usd, src_name = primary_listing(doc)
    if src_usd is not None:
        links.append(enrich_purchase_link({
            "store": store or "Primary",
            "name": src_name,
            "url": src_url,
            "price_native": src_usd,
            "currency": "USD",
            "price_rub": to_rub(src_usd, "USD"),
        }))
    for store, fn in store_searchers():
        for hit in _cached_store_hits(store, fn, query):
            if hit.get("price_rub") is None:
                continue
            nm = (hit.get("name") or "").lower()
            if re.search(r"\b(random|mystery|try to get|raffle|surprise)\b", nm):
                continue  # skip random-key raffles / mystery boxes
            # keep only results that actually match the game title (>= 50% token overlap)
            if match_score(hit.get("name", ""), query) < 0.5:
                continue
            if not region_compatible(doc, hit.get("name", ""), hit.get("description")):
                continue
            links.append(enrich_purchase_link(dict(hit)))
    links.sort(key=lambda x: x["price_rub"])
    return links


def _load_resume_skip():
    resume = _resume_file()
    if not resume.exists():
        return 0
    try:
        return int(json.loads(resume.read_text(encoding="utf-8")).get("completed_count", 0))
    except Exception:
        return 0


def _links_unchanged(old, new) -> bool:
    if old is None:
        return False
    try:
        return json.dumps(old, sort_keys=True, ensure_ascii=False) == json.dumps(
            new, sort_keys=True, ensure_ascii=False
        )
    except Exception:
        return old == new


def _fmt_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def _log_crossref_progress(msg: str) -> None:
    line = f"{datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(f"  {msg}", flush=True)
    try:
        _state_dir().mkdir(parents=True, exist_ok=True)
        with open(PROGRESS_LOG, "a", encoding="utf-8") as lf:
            lf.write(line + "\n")
    except Exception:
        pass


def _save_resume(
    completed_count,
    last_file,
    *,
    total_files: int | None = None,
    avg_seconds_per_file: float | None = None,
    eta_seconds: float | None = None,
):
    resume = _resume_file()
    resume.parent.mkdir(parents=True, exist_ok=True)
    remaining = None
    if total_files is not None:
        remaining = max(0, total_files - completed_count)
    payload = {
        "completed_count": completed_count,
        "total_files": total_files,
        "remaining": remaining,
        "avg_seconds_per_file": (
            round(avg_seconds_per_file, 2) if avg_seconds_per_file is not None else None
        ),
        "eta_remaining": _fmt_duration(eta_seconds) if eta_seconds is not None else None,
        "updated_at": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "last_file": str(last_file),
    }
    resume.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def run_crossref(limit=None, resume=True, reset_resume=False):
    global _SEARCH_CACHE
    import os

    _ensure_single_crossref()
    try:
        try:
            import scraper

            scraper.fetch_fx_rates()
        except Exception:
            pass
        _SEARCH_CACHE = {}
        if reset_resume or os.environ.get("CROSSREF_RESET") == "1":
            resume = _resume_file()
            if resume.exists():
                resume.unlink()
        skip = 0
        if resume:
            skip = int(os.environ.get("CROSSREF_SKIP", _load_resume_skip() or 0))
        files = sorted(iter_product_json_files())
        total = len(files)
        remaining_total = max(0, total - skip)
        every = int(os.environ.get("CROSSREF_PROGRESS_EVERY", "25"))
        if skip:
            _log_crossref_progress(
                f"crossref resume: {skip} of {total} done, {remaining_total} remaining"
            )
        else:
            _log_crossref_progress(f"crossref start: {total} product.json files")
        done = 0
        index = 0
        run_t0 = time.monotonic()
        for f in files:
            if index < skip:
                index += 1
                continue
            if limit and done >= limit:
                break
            try:
                doc = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                index += 1
                continue
            force = bool(doc.get("_crossref_force")) or bool(
                doc.get("region_signals") and not doc.get("purchase_links_region_aware")
            )
            links = crossref_product(doc)
            old_links = doc.get("purchase_links")
            had_fx = "fx" in doc
            doc.pop("fx", None)
            doc.pop("_crossref_force", None)
            if links and (force or not _links_unchanged(old_links, links)):
                doc["purchase_links_region_aware"] = True
                doc["purchase_links"] = links
                f.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            elif had_fx:
                f.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            index += 1
            done += 1
            elapsed = time.monotonic() - run_t0
            avg = elapsed / done if done else 0.0
            left = total - index
            eta = avg * left if done and left > 0 else 0.0
            _save_resume(
                index,
                f,
                total_files=total,
                avg_seconds_per_file=avg,
                eta_seconds=eta,
            )
            if done == 1 or done % every == 0 or index >= total:
                _log_crossref_progress(
                    f"crossref {index} of {total} | this run {done} | "
                    f"~{avg:.1f} s/file | ETA remaining {_fmt_duration(eta)}"
                )
        _log_crossref_progress(
            f"crossref finished: {index} of {total} indexed, {done} processed this run"
        )
    finally:
        _release_crossref_lock()


if __name__ == "__main__":
    for name, fn in store_searchers():
        print(f"== {name} ==")
        print(json.dumps(fn("GTA V"), ensure_ascii=False, indent=1))
