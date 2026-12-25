"""Download digital catalog items from Eneba (first configured source) into products/.

Layout per item:
  products/Digital product/<Series>/<GameFolder>/<Variant>/
    product.json, media/
  scripts/product_scraper/state/data/fx_rates.json — shared FX
"""
import os, re, json, ssl, time, base64, hashlib, urllib.request, urllib.parse, datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from catalog_fields import attach_source_fields
from catalog_media import MEDIA_DIR_NAME, media_rel
from paths import REPO_ROOT, catalog_dir, default_catalog_kind, ensure_catalog_layout, iter_product_json_files

ensure_catalog_layout()
PRODUCTS_DIR = catalog_dir(default_catalog_kind())
ROOT = REPO_ROOT

# ---- price model (user-specified, fixed) ----
USD_TO_NGN = 1460.0
NGN_PER_RUB = 15.3
PROFIT_MULT = 1.5

ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
AO_GET = "https://api.allorigins.win/get?url="

EDITION_WORDS = ["ultimate", "deluxe", "premium", "gold", "game of the year", "goty",
                 "definitive", "complete", "standard", "collector", "anniversary", "special"]

DRM_TO_PLATFORM = {
    "xbox": "Xbox", "psn": "PlayStation", "steam": "PC", "nintendo": "Switch",
    "windows-store": "PC", "gog-com": "PC", "gog": "PC", "ubisoft-connect": "PC",
    "ubisoft": "PC", "origin": "PC", "battle-net": "PC", "battlenet": "PC",
    "epic-games": "PC", "epic": "PC", "microsoft-store": "PC",
}

WORKSON_TO_PLATFORM = {
    "playstation 5": "PS5", "playstation 4": "PS4", "playstation 3": "PS3",
    "xbox series x": "Xbox Series", "xbox series s": "Xbox Series", "xbox one": "Xbox One",
    "xbox 360": "Xbox 360", "nintendo switch": "Switch", "nintendo wii u": "Wii U",
    "pc": "PC", "windows": "PC", "mac": "Mac", "linux": "PC",
}


def http_get(url, timeout=60, headers=None):
    req = urllib.request.Request(url, headers=headers or UA)
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    return r.read()


def direct_get(url, timeout=60):
    """Direct fetch (no proxy) — used when machine egresses from a non-blocked region."""
    return http_get(url, timeout=timeout).decode("utf-8", "ignore")


# ---- currency normalization: eneba serves prices in the VPN country's currency;
#      convert whatever currency to USD via live FX, then apply the user's formula ----
_FX_RATES = None


def fetch_fx_rates():
    global _FX_RATES
    if _FX_RATES:
        return _FX_RATES
    rates = {"USD": 1.0}
    try:
        req = urllib.request.Request("https://open.er-api.com/v6/latest/USD", headers=UA)
        r = urllib.request.urlopen(req, timeout=30, context=ctx)
        d = json.loads(r.read().decode("utf-8", "ignore"))
        rates.update(d.get("rates") or {})
        rates["USD"] = 1.0
    except Exception:
        pass
    _FX_RATES = rates
    try:
        from catalog_io import persist_shared_fx, persist_pricing_meta

        persist_shared_fx(rates)
        persist_pricing_meta(
            usd_to_ngn=USD_TO_NGN,
            ngn_per_rub=NGN_PER_RUB,
            profit_mult=PROFIT_MULT,
            formula=(
                "usd = eneba_price(any currency) -> USD via FX; naira = usd * 1460; "
                "cost_rub = naira / 15.3; sell_rub = cost_rub * 1.5"
            ),
        )
    except Exception:
        pass
    return rates


def usd_from(cents, currency):
    """Convert an amount in `currency` (cents) to USD float. Returns None if unknown."""
    rates = fetch_fx_rates()
    cur = (currency or "USD").upper()
    rate = rates.get(cur)
    if not rate:
        return None
    return (cents / 100.0) / rate


def fetch_page(url, timeout=60, tries=3):
    """Try direct first, fall back to allorigins proxy."""
    for i in range(tries):
        try:
            return direct_get(url, timeout=timeout)
        except Exception:
            pass
        try:
            return ao_get(url, timeout=timeout, tries=1)
        except Exception:
            pass
        time.sleep(3)
    raise RuntimeError(f"fetch_page failed {url}")


def ao_get(url, timeout=150, tries=4, backoff=4):
    target = AO_GET + urllib.parse.quote(url, safe="")
    last = None
    for i in range(tries):
        try:
            raw = http_get(target, timeout=timeout, headers={**UA, "Accept": "application/json"})
            j = json.loads(raw.decode("utf-8", "ignore"))
            c = j.get("contents", "")
            if isinstance(c, str) and c:
                if re.fullmatch(r"[A-Za-z0-9+/=\s]*", c[:400]) and len(c) > 500:
                    try:
                        c = base64.b64decode(c).decode("utf-8", "ignore")
                    except Exception:
                        pass
                return c
            last = RuntimeError("empty contents")
        except Exception as e:
            last = e
            time.sleep(backoff * (i + 1))
    raise RuntimeError(f"ao_get failed {url}: {last}")


def extract_apollo(html):
    m = re.search(r'<script id="__APOLLO_STATE__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def _resolve(apollo, node):
    if isinstance(node, dict) and "__ref" in node:
        return apollo.get(node["__ref"], {})
    return node


def _amount(auction):
    """Return (amount_cents, currency) for an auction's price, or None."""
    if not isinstance(auction, dict):
        return None
    for k, v in auction.items():
        if k.startswith("price(") and isinstance(v, dict):
            amt = v.get("amount")
            if isinstance(amt, (int, float)):
                return amt, (v.get("currency") or "USD")
    return None


def html_to_text(html):
    if not html:
        return ""
    s = re.sub(r"<br\s*/?>", "\n", html, flags=re.I)
    s = re.sub(r"</(p|h1|h2|h3|h4|li|div|tr)>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "- ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("\xa0", " ").replace("&amp;", "&").replace("&nbsp;", " ")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def normalize_platform(drm_slug, works_on, name):
    for w in works_on or []:
        key = w.lower().strip()
        if key in WORKSON_TO_PLATFORM:
            return WORKSON_TO_PLATFORM[key]
    if drm_slug:
        key = drm_slug.lower().strip()
        if key in DRM_TO_PLATFORM:
            return DRM_TO_PLATFORM[key]
    return "PC"


def extract_edition(name):
    n = (name or "").lower()
    if "ultimate" in n:
        return "Ultimate"
    if "definitive" in n:
        return "Definitive"
    if "game of the year" in n or "goty" in n:
        return "GOTY"
    if "complete" in n:
        return "Complete"
    if "collector" in n:
        return "Collector"
    if "deluxe" in n:
        return "Deluxe"
    if "premium" in n:
        return "Premium"
    if "gold" in n:
        return "Gold"
    if "anniversary" in n:
        return "Anniversary"
    if "special" in n:
        return "Special"
    return "Standard"


def series_of(base):
    t = (base or "").lower()
    if "grand theft auto" in t or re.search(r"\bgta\b", t):
        return "GTA"
    if "call of duty" in t:
        return "Call of Duty"
    if "red dead" in t:
        return "Red Dead"
    if "assassin" in t:
        return "Assassin's Creed"
    if "fifa" in t or "ea sports fc" in t:
        return "FIFA"
    if "need for speed" in t:
        return "Need for Speed"
    if "battlefield" in t:
        return "Battlefield"
    if "the elder scrolls" in t:
        return "Elder Scrolls"
    if "fallout" in t:
        return "Fallout"
    if "resident evil" in t:
        return "Resident Evil"
    if "far cry" in t:
        return "Far Cry"
    if "forza" in t:
        return "Forza"
    if "halo" in t:
        return "Halo"
    if "counter-strike" in t or "counter strike" in t:
        return "Counter-Strike"
    if "tom clancy" in t:
        return "Tom Clancy"
    words = re.sub(r"[^a-z0-9 ]", " ", t).split()
    return " ".join(words[:2]).title() if words else "Other"


def game_folder_of(series, base):
    """Display game title, e.g. 'GTA 6' (space kept for folder-name variant)."""
    t = re.sub(r"\s+", " ", base or "").strip()
    if series == "GTA":
        m = re.search(r"(?:grand theft auto|gta)\s*:?\s*([ivxlc]+|\d+)\b", t, re.I)
        if m:
            roman = {"VI": "6", "V": "5", "IV": "4", "III": "3", "II": "2", "I": "1"}
            return "GTA " + roman.get(m.group(1).upper(), m.group(1).upper())
        m2 = re.search(r"(?:grand theft auto|gta)\s*:\s*(.+)", t, re.I)
        if m2:
            return "GTA " + m2.group(1).strip()
        return "GTA"
    return t


def game_dir_name(game):
    """Filesystem folder for the game level. GTA keeps the compact 'GTA6' form;
    everything else keeps its natural spaces, e.g. 'Elden Ring'."""
    if game and re.match(r"^GTA(\s|$)", game):
        return folder_safe(re.sub(r"\s+", "", game))
    return folder_safe(game, 60) or "Game"


def strip_suffix(name, region_names):
    s = (name or "").replace("|", " ").replace("&", " and ")
    for rn in region_names or []:
        if rn:
            s = re.sub(r"\s+" + re.escape(rn) + r"\s*$", "", s, flags=re.I)
            s = re.sub(re.escape(rn) + r"\s*$", "", s, flags=re.I)
    s = re.sub(r"\s+(Key|Account|Code|Gift|Digital)\s*$", "", s, flags=re.I)
    s = re.sub(r"\s*\([^)]*(Xbox|PlayStation|PS\d|PC|Switch|Steam|Series|Nintendo|Windows)[^)]*\)", "", s, flags=re.I)
    for w in ["XBOX LIVE", "XBOX", "STEAM", "PSN", "PLAYSTATION", "NINTENDO SWITCH", "NINTENDO",
              "UBISOFT CONNECT", "UBISOFT", "ORIGIN", "GOG.COM", "GOG", "WINDOWS STORE", "EPIC GAMES",
              "BATTLE.NET", "OFFICIAL WEBSITE", "ROCKSTAR GAMES LAUNCHER", "ROCKSTAR SOCIAL CLUB",
              "ROCKSTAR", "EA APP", "EA PLAY", "EA ORIGIN", "PC"]:
        s = re.sub(r"\s+" + re.escape(w) + r"\s*$", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip().strip("-").strip()


def account_type_of(name, desc):
    blob = ((name or "") + " " + (desc or "")).lower()
    if re.search(r"\b(shared|offline|steam account|account)\b", blob):
        return "shared"
    return "personal"


def slugify(s, maxlen=80):
    s = re.sub(r"[^a-z0-9]+", "_", (s or "").lower()).strip("_")
    return s[:maxlen].strip("_")


def folder_safe(s, maxlen=80):
    """Preserve case/spaces but strip filesystem-illegal characters."""
    s = (s or "").replace(":", "").replace("|", " ")
    s = re.sub(r'[<>"/\\?*\x00-\x1f]', "_", s)
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return s[:maxlen].rstrip(" .")


def _fold(s):
    """Replace runs of whitespace with a single underscore (keep case)."""
    return re.sub(r"\s+", "_", (s or "").strip())


def variant_name(p):
    """Folder name for a product, e.g. 'GTA 6_PS5_united_states'."""
    parts = [folder_safe(p["game"])]
    if p["edition"] != "Standard":
        parts.append(folder_safe(p["edition"]))
    parts.append(_fold(p["platform"]))
    parts.append(_fold(p["region"]).lower())
    v = "_".join(parts)
    if p["account_type"] == "shared":
        v += "_shared"
    return folder_safe(v)


def unique_key(p, *, variant_suffix: str | None = None, platforms: list | None = None):
    from catalog_identity import catalog_unique_key

    plats = platforms or p.get("platforms")
    return catalog_unique_key(
        game=p["game"],
        edition=p.get("edition"),
        platform=p.get("platform") or "PC",
        region=p["region"],
        account_type=p.get("account_type") or "personal",
        platforms=plats,
        variant_suffix=variant_suffix,
    )


def canonical_key(game, edition, platform, region, account_type="personal", platforms=None):
    from catalog_identity import catalog_unique_key

    return catalog_unique_key(
        game=game,
        edition=edition,
        platform=platform,
        region=region,
        account_type=account_type,
        platforms=platforms,
    )


def load_existing_keys():
    """Scan Digital + Physical catalog trees for existing product.json keys."""
    seen = {}
    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        k = doc.get("unique_key")
        if not k:
            k = canonical_key(
                doc.get("game") or "",
                doc.get("edition") or "Standard",
                doc.get("platform") or "",
                doc.get("activation_country") or doc.get("region") or "Global",
                doc.get("account_type") or "personal",
                platforms=doc.get("platforms"),
            )
        seen[k] = doc
    return seen


def parse_product(apollo):
    prod = None
    for k, v in apollo.items():
        if k.startswith("Product::") and isinstance(v, dict) and "slug" in v:
            prod = v
            break
    if not prod:
        return None
    if prod.get("isMysteryProduct"):
        return None  # skip "1 Random Steam key" style mystery bundles
    if re.search(r"\brandom\b", prod.get("name") or "", re.I):
        return None  # skip random-key bundles

    slug = prod.get("slug")
    name = prod.get("name") or slug
    regions = [r.get("name") for r in (prod.get("regions") or []) if isinstance(r, dict) and r.get("name")]
    region = regions[0] if regions else "Global"

    drm = prod.get("drm") or {}
    drm_name = drm.get("name") if isinstance(drm, dict) else None
    drm_slug = drm.get("slug") if isinstance(drm, dict) else None

    typ = prod.get("type") or {}
    type_label = typ.get("label") if isinstance(typ, dict) else None

    desc = prod.get("description") or {}
    desc_text = desc.get("text") if isinstance(desc, dict) else None

    base = strip_suffix(name, regions)
    series = series_of(base)
    game = game_folder_of(series, base)
    edition = extract_edition(name)
    account_type = account_type_of(name, desc_text)

    works_on = [w.get("label") for w in (prod.get("worksOn") or []) if isinstance(w, dict) and w.get("label")]
    platform = normalize_platform(drm_slug, works_on, name)

    langs = prod.get("languages") or []
    languages = []
    for l in langs:
        if isinstance(l, str):
            languages.append(l)
        elif isinstance(l, dict) and l.get("name"):
            languages.append(l["name"])

    genres = [g.get("name") for g in (prod.get("genres") or []) if isinstance(g, dict) and g.get("name")]
    developers = [d for d in (prod.get("developers") or []) if isinstance(d, str)]
    publishers = [p.get("name") for p in (prod.get("publishersCollection") or []) if isinstance(p, dict) and p.get("name")]
    developer = developers[0] if developers else (publishers[0] if publishers else None)
    publisher = publishers[0] if publishers else developer

    # images: pick the highest-resolution cover and only the largest media set
    def _size_of(key):
        m = re.search(r"(\d+)", key)
        return int(m.group(1)) if m else 0

    cover = None
    best_cover = 0
    for key in prod.keys():
        if key.startswith("cover({"):
            sz = _size_of(key)
            if sz >= best_cover:
                best_cover = sz
                cv = prod.get(key)
                if isinstance(cv, dict):
                    cover = cv.get("src2x") or cv.get("src")
    gallery = []
    best_media = 0
    for key in prod.keys():
        if key.startswith("media({"):
            sz = _size_of(key)
            if sz > best_media:
                best_media = sz
                gallery = []
            if sz == best_media:
                for it in (prod[key] or []):
                    if isinstance(it, dict) and it.get("src"):
                        gallery.append(it["src"])

    # prices: capture EVERY visible auction (preferred + all auctions() edges),
    # not just the cheapest, so we can store 3-5 supplier fallback links.
    offers = []  # list of {cents, currency, offer_id, merchant}
    seen_offers = set()
    a = _amount(_resolve(apollo, prod.get("preferredAuction")))
    if a is not None:
        offers.append({"cents": a[0], "currency": a[1], "offer_id": None, "merchant": None})
        seen_offers.add(a[0])
    for key in sorted(prod.keys()):
        if not key.startswith("auctions("):
            continue
        auc = prod[key]
        if not isinstance(auc, dict):
            continue
        for edge in (auc.get("edges") or []):
            node = _resolve(apollo, edge.get("node"))
            if not isinstance(node, dict):
                continue
            a = _amount(node)
            if a is None:
                continue
            merchant = None
            m = node.get("merchant")
            if isinstance(m, dict):
                merchant = m.get("name") or m.get("slug")
            elif isinstance(m, str):
                merchant = m
            offers.append(
                {
                    "cents": a[0],
                    "currency": a[1],
                    "offer_id": node.get("id"),
                    "merchant": merchant,
                }
            )
    cheapest = None  # (cents, currency)
    cheapest_usd = None
    for off in offers:
        usd = usd_from(off["cents"], off["currency"])
        if usd is None:
            continue
        if cheapest_usd is None or usd < cheapest_usd:
            cheapest_usd = usd
            cheapest = (off["cents"], off["currency"])

    rel = prod.get("releasedAt")
    release_date = rel[:10] if isinstance(rel, str) and len(rel) >= 10 else None

    return {
        "slug": slug, "name": name, "base_title": base, "series": series, "game": game,
        "edition": edition, "platform": platform, "drm": drm_name, "drm_slug": drm_slug,
        "region": region, "regions": regions, "account_type": account_type,
        "works_on": works_on, "languages": languages, "genres": genres,
        "developer": developer, "publisher": publisher,
        "product_type": prod.get("category") or "DIGITAL",
        "release_date": release_date, "type_label": type_label,
        "description": html_to_text(desc_text), "description_html": desc_text,
        "cover": cover, "gallery": gallery, "cheapest_usd": cheapest_usd,
        "cheapest_source_cents": cheapest[0] if cheapest else None,
        "cheapest_source_currency": cheapest[1] if cheapest else None,
        "offers_seen": len(offers),
        "all_offers": offers,
    }


def compute_prices(usd):
    ngn = usd * USD_TO_NGN
    cost_rub = ngn / NGN_PER_RUB
    sell_rub = cost_rub * PROFIT_MULT
    return {
        "eneba_price_usd": round(usd, 2),
        "price_ngn": round(ngn, 2),
        "cost_rub": round(cost_rub, 2),
        "yandex_selling_price_rub": round(sell_rub, 2),
    }


def build_description(p):
    lines = []
    if p["description"]:
        lines.append(p["description"])
    lines.append("")
    lines.append(f"Platform: {p['platform']}" + (f" ({p['drm']})" if p["drm"] else "") + ".")
    lines.append(f"Region: {p['region']}.")
    if p["works_on"]:
        lines.append("Works on: " + ", ".join(p["works_on"]) + ".")
    if p["languages"]:
        lines.append("Languages: " + ", ".join(p["languages"]) + ".")
    if p["publisher"] or p["developer"]:
        lines.append((f"Publisher: {p['publisher']}. " if p["publisher"] else "") +
                     (f"Developer: {p['developer']}." if p["developer"] else ""))
    if p["release_date"]:
        lines.append(f"Release date: {p['release_date']}.")
    lines.append(f"Buy this exact listing on Eneba: https://www.eneba.com/us/{p['slug']}")
    return "\n".join(l for l in lines if l != "").strip()


def download_image(url, dest_dir, filename):
    try:
        data = http_get(url, timeout=60)
        ext = ".jpg"
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            ext = ".png"
        elif data[:6] in (b"GIF87a", b"GIF89a"):
            ext = ".gif"
        elif data[:4] == b"RIFF":
            ext = ".webp"
        fn = filename.rsplit(".", 1)[0] + ext
        (dest_dir / fn).write_bytes(data)
        return fn
    except Exception:
        return None


def save_product(p, apollo, *, catalog_kind: str | None = None):
    from catalog_identity import enrich_platform_on_parse

    enrich_platform_on_parse(p)
    from catalog_identity import identity_axes_from_doc, variant_name_from_axes

    root = catalog_dir(catalog_kind or default_catalog_kind())
    series_dir = folder_safe(p["series"], 40) or "Other"
    game_dir = game_dir_name(p["game"])
    dest = root / series_dir / game_dir / variant_name_from_axes(identity_axes_from_doc(p))
    img_dir = dest / MEDIA_DIR_NAME
    img_dir.mkdir(parents=True, exist_ok=True)

    # download cover + gallery concurrently (order preserved, up to 30 unique)
    urls = []
    _seen = set()
    if p["cover"]:
        urls.append(p["cover"])
        _seen.add(p["cover"])
    for u in p["gallery"]:
        if len(urls) >= 30 or u in _seen:
            continue
        _seen.add(u)
        urls.append(u)

    def dl(i_u):
        i, u = i_u
        name = "cover.jpg" if i == 0 else f"image_{i+1:02d}.jpg"
        return i, download_image(u, img_dir, name)

    slots = [None] * len(urls)
    with ThreadPoolExecutor(max_workers=8) as ex:
        for i, fn in ex.map(dl, enumerate(urls)):
            if fn:
                slots[i] = media_rel(fn)
    images = [s for s in slots if s]

    prices = compute_prices(p["cheapest_usd"]) if p["cheapest_usd"] is not None else None
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    eneba_url = f"https://www.eneba.com/us/{p['slug']}"

    doc = {
        "unique_key": unique_key(p, platforms=p.get("platforms")),
        "name": p["name"],
        "series": p["series"],
        "game": p["game"],
        "edition": p["edition"],
        "platform": p["platform"],
        "drm": p["drm"],
        "region": p["region"],
        "account_type": p["account_type"],
        "works_on": p["works_on"],
        "languages": p["languages"],
        "genres": p["genres"],
        "release_date": p["release_date"],
        "publisher": p["publisher"],
        "developer": p["developer"],
        "product_type": p["product_type"],
        "listing_body": (p.get("description") or "").strip(),
        "eneba_price_source_cents": p["cheapest_source_cents"],
        "eneba_price_source_currency": p["cheapest_source_currency"],
        "offers_seen": p["offers_seen"],
        "price_source": eneba_url,
        "price_ngn": prices["price_ngn"] if prices else None,
        "cost_rub": prices["cost_rub"] if prices else None,
        "yandex_selling_price_rub": prices["yandex_selling_price_rub"] if prices else None,
        "images": images,
        "image_source_url": p["cover"],
        "yandex_offer": {
            "shopSku": p["slug"],
            "name": p["name"],
            "description": "",
            "vendor": p["publisher"],
            "pictures": images,
            "price": {"value": prices["yandex_selling_price_rub"], "currencyId": "RUR"} if prices else None,
            "vat": "NOT_APPLICABLE",
            "type": "DIGITAL",
        },
        "notes": "Cheapest offer from primary source (Eneba). Not published to Yandex.",
    }
    # 3-5 supplier fallback links: every eneba offer, cheapest first, so the
    # supply bot can switch supplier when one is out of stock.
    purchase_links = []
    for off in sorted((p.get("all_offers") or []), key=lambda o: (o.get("cents") is None, o.get("cents") or 0)):
        usd = usd_from(off.get("cents"), off.get("currency"))
        if usd is None:
            continue
        rub = round(usd * USD_TO_NGN / NGN_PER_RUB, 2)
        link = {
            "store": "eneba",
            "url": eneba_url,
            "price_native": round(usd, 2),
            "currency": "USD",
            "price_rub": rub,
        }
        if off.get("offer_id"):
            link["offer_id"] = off["offer_id"]
        if off.get("merchant"):
            link["name"] = off["merchant"]
        purchase_links.append(link)
    if purchase_links:
        doc["purchase_links"] = purchase_links
    if p.get("platforms"):
        doc["platforms"] = p["platforms"]
    kind = catalog_kind or default_catalog_kind()
    attach_source_fields(
        doc,
        store="Eneba",
        url=eneba_url,
        slug=p["slug"],
        price_usd=prices["eneba_price_usd"] if prices else None,
        catalog_kind=kind,
    )
    doc["catalog_kind"] = kind
    doc["type_label"] = p.get("type_label")
    from catalog_enrich import enrich_product_dict

    enrich_product_dict(doc)
    fetch_fx_rates()
    (dest / "product.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest, doc


def write_index(series_dir, game_dir):
    """Deprecated: indexes removed — use product.json only."""
    return None


def process_slug(slug, seen, quiet=False, force=False, catalog_kind=None, filters=None):
    """Fetch + parse + save one slug; returns dict of product (or None)."""
    url = f"https://www.eneba.com/{slug}"
    html = fetch_page(url)
    apollo = extract_apollo(html)
    if not apollo:
        return None
    p = parse_product(apollo)
    if not p:
        return None
    blob = (p["name"] + " " + (p["description"] or "")).lower()
    if "vpn" in blob:
        return None  # exclude VPN products
    if p["cheapest_usd"] is None:
        return None  # no active offers (sold out) — nothing to buy/resell
    kind = catalog_kind or default_catalog_kind()
    if filters is not None:
        from crossref import to_rub
        from collect.listing_signals import ListingSignals

        usd = p["cheapest_usd"]
        rub = to_rub(usd, "USD") if usd is not None else None
        if not filters.match_listing(
            ListingSignals(
                name=p.get("name") or "",
                brand=p.get("publisher"),
                series=p.get("series"),
                catalog_kind=kind,
                price_usd=usd,
                price_rub=rub,
            )
        ):
            return None
    from catalog_identity import enrich_platform_on_parse

    enrich_platform_on_parse(p)
    key = unique_key(p, platforms=p.get("platforms"))
    if key in seen and not force:
        existing = seen[key]
        if p["cheapest_usd"] is not None and (existing.get("eneba_price_usd") is None or p["cheapest_usd"] < existing["eneba_price_usd"]):
            existing["_replaced_by_cheaper"] = p["slug"]
        return None
    dest, doc = save_product(p, apollo, catalog_kind=kind)
    seen[key] = doc
    series_dir = folder_safe(p["series"], 40) or "Other"
    game_dir = game_dir_name(p["game"])
    if not quiet:
        print(f"  OK  {doc['name']}  ${p['cheapest_usd']}  ->  {dest.relative_to(ROOT)}")
    return doc
