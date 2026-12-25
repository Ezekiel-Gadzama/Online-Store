"""Stable catalog identity: unique_key and folder names from all purchasable axes.

Yandex: one offer per purchasable SKU. Multi-platform keys (Xbox + PC) → one row with
``platforms[]``; do not put a single title-inferred platform in ``unique_key``.
Split on denomination, distinct edition SKUs (Deluxe vs Standard as separate buys),
``platform_sku`` when the PDP sells per-platform offers, and activation region when not global.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote, urlparse

import scraper

WORKSON_TO_PLATFORM: dict[str, str] = {
    "playstation 5": "PS5",
    "playstation 4": "PS4",
    "playstation 3": "PS3",
    "xbox series x": "Xbox Series",
    "xbox series s": "Xbox Series",
    "xbox one": "Xbox One",
    "xbox 360": "Xbox 360",
    "nintendo switch": "Switch",
    "nintendo wii u": "Wii U",
    "pc": "PC",
    "windows": "PC",
    "mac": "Mac",
    "linux": "PC",
}

_TITLE_PLATFORM_SCAN: tuple[tuple[str, str], ...] = (
    ("playstation 5", "PS5"),
    ("ps5", "PS5"),
    ("playstation 4", "PS4"),
    ("ps4", "PS4"),
    ("xbox series x|s", "Xbox Series"),
    ("xbox series", "Xbox Series"),
    ("xbox one", "Xbox One"),
    ("xbox", "Xbox"),
    ("nintendo switch", "Switch"),
    ("switch", "Switch"),
    ("steam", "PC"),
    ("microsoft store", "PC"),
    ("gog", "PC"),
    ("epic games", "PC"),
    ("ubisoft", "PC"),
    ("origin", "PC"),
    ("pc", "PC"),
)

VARIANT_AXES: tuple[str, ...] = (
    "denomination",
    "sku_id",
    "season",
    "language",
    "platform_sku",
    "listing_card",
)

_DENOM_CURRENCY = re.compile(
    r"(?:€|eur|\$|usd|£|gbp)\s*([\d][\d.,]*)|"
    r"([\d][\d.,]*)\s*(?:€|eur|\$|usd|£|gbp)|"
    r"([\d][\d.,]*)\s*(v-?bucks|vbucks|robux|minecoins|fc\s*points?|cod\s*points?)",
    re.I,
)
_DENOM_GIFT = re.compile(
    r"gift\s*card\s*([\d][\d.,]*)|"
    r"([\d][\d.,]*)\s*(?:months?|month|мес|meses)",
    re.I,
)
_DENOM_NETFLIX = re.compile(r"\b(basic|standard|premium|ultimate)\b", re.I)
_URL_SKU = re.compile(r"/(?:p|product|sku|item)/([^/?#]+)", re.I)
# Store-wide labels — not distinct per PDP; use URL listing slug instead.
_GENERIC_MERCHANT_SKU = frozenset(
    {
        "instantgaming",
        "instant_gaming",
        "mmoga",
        "cdkeys",
        "cjscdkeys",
        "offgamers",
        "startselect",
        "eneba",
        "seagm",
        "hrk",
        "difmark",
        "playasia",
        "nuuvem",
        "recharge",
    }
)
_EXPLICIT_GLOBAL = re.compile(r"\(global\)|region\s*free|worldwide", re.I)


def _merchant_sku_is_listing_specific(slug: str) -> bool:
    """True when slug identifies one offer, not the whole shop."""
    s = _slug_axis(slug, maxlen=48)
    if not s or s in _GENERIC_MERCHANT_SKU:
        return False
    if re.search(r"\d{4,}", s):
        return True
    return len(s) > 20


def explicit_global_in_name(name: str | None) -> bool:
    return bool(_EXPLICIT_GLOBAL.search(name or ""))


def extract_denomination(name: str | None, doc: dict[str, Any] | None = None) -> str | None:
    doc = doc or {}
    if doc.get("denomination"):
        return _slug_axis(str(doc["denomination"]))
    n = name or ""
    m = _DENOM_CURRENCY.search(n)
    if m:
        amount = (m.group(1) or m.group(2) or m.group(3) or "").replace(",", ".")
        unit = (m.group(4) or "").lower().replace(" ", "")
        if unit:
            return _slug_axis(f"{amount}{unit}")
        cur = "usd" if "$" in n.lower() or "usd" in n.lower() else "eur"
        if "£" in n or "gbp" in n.lower():
            cur = "gbp"
        return _slug_axis(f"{amount}{cur}")
    m = _DENOM_GIFT.search(n)
    if m:
        val = m.group(1) or m.group(2)
        if val:
            return _slug_axis(f"gift{val}")
    if "netflix" in n.lower():
        tm = _DENOM_NETFLIX.search(n)
        if tm:
            return _slug_axis(tm.group(1))
    return None


def extract_merchant_sku(doc: dict[str, Any]) -> str | None:
    if doc.get("merchant_sku"):
        sk = _slug_axis(str(doc["merchant_sku"]), maxlen=48)
        if _merchant_sku_is_listing_specific(sk):
            return sk
    offer = doc.get("yandex_offer") if isinstance(doc.get("yandex_offer"), dict) else {}
    sku = offer.get("shopSku") if isinstance(offer, dict) else None
    if sku:
        sk = _slug_axis(str(sku), maxlen=48)
        if _merchant_sku_is_listing_specific(sk) and not re.search(
            r"^(startselect|offgamers|eneba|cdkeys)_", str(sku), re.I
        ):
            return sk
    url = doc.get("source_url") or doc.get("harvest_listing_id") or ""
    if "#title-" in url:
        frag = url.split("#title-", 1)[1]
        if frag:
            return _slug_axis(frag[:60], maxlen=48)
    if url.startswith("http"):
        parsed = urlparse(url)
        tail = (parsed.path or "").rstrip("/").split("/")[-1]
        if tail and len(tail) > 3 and not tail.isdigit():
            return _slug_axis(unquote(tail), maxlen=48)
        m = _URL_SKU.search(url)
        if m:
            return _slug_axis(unquote(m.group(1)), maxlen=48)
    return None


def infer_platforms_from_title(name: str | None) -> list[str]:
    if not name:
        return []
    t = name.lower()
    found: list[str] = []
    seen: set[str] = set()
    for pattern, label in _TITLE_PLATFORM_SCAN:
        if not re.search(pattern, t) or label in seen:
            continue
        if label == "Xbox" and "Xbox Series" in seen:
            continue
        if label == "Xbox Series" and "Xbox" in seen:
            found = [x for x in found if x != "Xbox"]
            seen.discard("Xbox")
        found.append(label)
        seen.add(label)
    return found


def _platforms_from_works_on(works_on: list | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in works_on or []:
        key = (raw if isinstance(raw, str) else str(raw)).lower().strip()
        label = WORKSON_TO_PLATFORM.get(key)
        if label and label not in seen:
            out.append(label)
            seen.add(label)
    return out


def platforms_from_doc(doc: dict[str, Any]) -> list[str]:
    plats = _platforms_from_works_on(doc.get("works_on"))
    for p in doc.get("platforms") or []:
        if p and p not in plats:
            plats.append(str(p))
    if not plats:
        plats = infer_platforms_from_title(doc.get("name"))
    stored = (doc.get("platform") or "").strip()
    if not plats and stored:
        plats = [stored]
    ptype = doc.get("product_type")
    if not plats and ptype in ("subscription", "digital_software", "marketplace_digital"):
        return ["Web"]
    return plats or ["PC"]


def platform_from_doc(doc: dict[str, Any]) -> str:
    """Primary platform label for display / single-platform keys."""
    return platforms_from_doc(doc)[0]


def edition_in_unique_key(edition: str | None) -> bool:
    return (edition or "Standard").strip().lower() not in ("standard", "")


def is_multi_platform(platforms: list[str] | None) -> bool:
    return bool(platforms and len(platforms) > 1)


def catalog_unique_key(
    *,
    game: str,
    edition: str | None,
    platform: str,
    region: str,
    account_type: str = "personal",
    platforms: list[str] | None = None,
    variant_suffix: str | None = None,
) -> str:
    parts = [_slug_axis(game, maxlen=120)]
    if edition_in_unique_key(edition):
        parts.append((edition or "").strip().lower())
    plats = platforms if platforms else ([platform] if platform else ["PC"])
    if not is_multi_platform(plats):
        plat = (plats[0] or "PC").lower().replace(" ", "")
        parts.append(plat)
    reg = (region or "Global").strip().lower()
    if reg not in ("global", "worldwide", ""):
        parts.append(reg)
    k = "|".join(parts)
    if account_type == "shared":
        k += "|shared"
    if variant_suffix:
        k += f"|{variant_suffix}"
    return k


def edition_from_doc(doc: dict[str, Any]) -> str:
    ed = (doc.get("edition") or "").strip()
    if ed and ed.lower() != "standard":
        return ed
    return scraper.extract_edition(doc.get("name") or "")


def region_for_identity(doc: dict[str, Any]) -> str:
    ac = doc.get("activation_country") or doc.get("region") or "Global"
    return str(ac)


def identity_axes_from_doc(doc: dict[str, Any]) -> dict[str, Any]:
    game = doc.get("game") or ""
    edition = edition_from_doc(doc)
    platforms = platforms_from_doc(doc)
    platform = platforms[0]
    region = region_for_identity(doc)
    account_type = doc.get("account_type") or "personal"
    name = doc.get("name") or ""
    denomination = extract_denomination(name, doc)
    merchant_sku = extract_merchant_sku(doc)
    axes: dict[str, Any] = {
        "game": game,
        "edition": edition,
        "platform": platform,
        "region": region,
        "account_type": account_type,
        "denomination": denomination,
        "merchant_sku": merchant_sku,
    }
    if is_multi_platform(platforms):
        axes["platforms"] = platforms
    return axes


def _slug_axis(s: str, maxlen: int = 32) -> str:
    s = re.sub(r"[^a-z0-9]+", "", (s or "").lower())
    return s[:maxlen] or ""


def unique_key_from_axes(axes: dict[str, Any], *, variant_suffix: str | None = None) -> str:
    k = catalog_unique_key(
        game=axes["game"],
        edition=axes["edition"],
        platform=axes["platform"],
        region=axes["region"],
        account_type=axes.get("account_type") or "personal",
        platforms=axes.get("platforms"),
        variant_suffix=variant_suffix,
    )
    extra: list[str] = []
    if axes.get("denomination"):
        denom = axes["denomination"]
        if f"denom:{denom}" not in k:
            extra.append(f"denom:{denom}")
    if axes.get("merchant_sku"):
        sk = axes["merchant_sku"]
        if sk and f"sku:{sk}" not in k and sk not in k.replace("|", ""):
            extra.append(f"sku:{sk}")
    if extra:
        k += "|" + "|".join(extra)
    return k


def variant_name_from_axes(axes: dict[str, Any]) -> str:
    plat = axes["platform"]
    if is_multi_platform(axes.get("platforms")):
        plat = "Multi"
    p = {
        "game": axes["game"],
        "edition": axes["edition"],
        "platform": plat,
        "region": axes["region"],
        "account_type": axes.get("account_type") or "personal",
    }
    v = scraper.variant_name(p)
    suffix_parts: list[str] = []
    if axes.get("denomination"):
        suffix_parts.append(axes["denomination"])
    if axes.get("merchant_sku") and axes["merchant_sku"] not in v.lower().replace("_", ""):
        suffix_parts.append(axes["merchant_sku"][:24])
    if suffix_parts:
        v = scraper.folder_safe(f"{v}_{'_'.join(suffix_parts)}")
    return v


def apply_identity_to_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Refresh edition/platform/denomination fields and unique_key from doc content."""
    variants = merge_harvest_variants(
        doc.get("harvest_variants"),
        infer_variants_from_title(doc.get("name")),
    )
    if variants:
        doc["harvest_variants"] = variants
    axes = identity_axes_from_doc(doc)
    if axes["edition"] and axes["edition"] != "Standard":
        doc["edition"] = axes["edition"]
    doc["platform"] = axes["platform"]
    if axes.get("platforms"):
        doc["platforms"] = axes["platforms"]
    else:
        doc.pop("platforms", None)
    if axes.get("denomination"):
        doc["denomination"] = axes["denomination"]
    if axes.get("merchant_sku"):
        doc["merchant_sku"] = axes["merchant_sku"]
    doc["identity_axes"] = {k: v for k, v in axes.items() if v}
    suffix = variant_key_suffix(variants)
    doc["unique_key"] = unique_key_from_axes(axes, variant_suffix=suffix or None)
    return doc


def norm_source_url(url: str | None) -> str:
    if not url:
        return ""
    u = url.strip().split("#")[0].rstrip("/").lower()
    return u


_DENOM_MONEY = re.compile(
    r"(?:€|eur|\$|usd|£|gbp)\s*([\d][\d.,]*)|"
    r"([\d][\d.,]*)\s*(?:€|eur|\$|usd|£|gbp)",
    re.I,
)
_VBUCKS = re.compile(r"([\d][\d.,]*)\s*v[- ]?bucks?", re.I)
_MONTHS = re.compile(r"(\d+)\s*month", re.I)
_SEASON = re.compile(r"\b(season\s*\d+|chapter\s*\d+|year\s*\d+)\b", re.I)


def infer_variants_from_title(name: str | None) -> dict[str, str]:
    """Purchasable axes from title at harvest time (not platform — use ``platforms[]``)."""
    out: dict[str, str] = {}
    if not name:
        return out
    m = _DENOM_MONEY.search(name)
    if m:
        raw = (m.group(1) or m.group(2) or "").replace(",", ".")
        sym = "usd"
        if "€" in name or "eur" in name.lower():
            sym = "eur"
        elif "£" in name or "gbp" in name.lower():
            sym = "gbp"
        out["denomination"] = f"{sym}{raw}"
    m = _VBUCKS.search(name)
    if m:
        out["denomination"] = f"vbucks{m.group(1).replace(',', '')}"
    m = _MONTHS.search(name)
    if m:
        out["denomination"] = out.get("denomination") or f"{m.group(1)}mo"
    m = _SEASON.search(name)
    if m:
        out["season"] = m.group(1).strip()
    return out


def merge_harvest_variants(*parts: dict[str, str] | None) -> dict[str, str]:
    merged: dict[str, str] = {}
    for raw in parts:
        if not raw:
            continue
        for k, v in raw.items():
            if k not in VARIANT_AXES or not v:
                continue
            merged[k] = str(v).strip()
    return merged


def variant_key_suffix(variants: dict[str, str] | None) -> str:
    if not variants:
        return ""
    bits: list[str] = []
    for axis in VARIANT_AXES:
        val = variants.get(axis)
        if not val:
            continue
        s = _slug_axis(val)
        if s:
            bits.append(f"{axis}:{s}")
    return "|".join(bits)


def folder_variant_extra(variants: dict[str, str] | None) -> str:
    if not variants:
        return ""
    for key in ("denomination", "season", "sku_id"):
        val = variants.get(key)
        if val:
            return re.sub(r"\s+", "_", val.strip())[:40]
    return ""


def listing_dedupe_key(
    norm_url: str,
    region_label: str | None,
    variants: dict[str, str] | None = None,
) -> str:
    """Harvest dedupe: URL + activation region + variant axes (not platform in title)."""
    from harvest_region import listing_dedupe_key as _region_key

    base = _region_key(norm_url, region_label)
    suf = variant_key_suffix(variants)
    return f"{base}|{suf}" if suf else base


def enrich_platform_on_parse(p: dict[str, Any]) -> None:
    """Set platform / platforms on a scrape-time product dict before unique_key."""
    doc_like = {
        "name": p.get("name"),
        "platform": p.get("platform"),
        "works_on": p.get("works_on"),
        "product_type": p.get("product_type"),
    }
    plats = platforms_from_doc(doc_like)
    p["platform"] = plats[0]
    if len(plats) > 1:
        p["platforms"] = plats
    elif "platforms" in p:
        p.pop("platforms", None)