"""Detect non-product harvest URLs and catalog rows (CSS assets, category pages, …)."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

_PLAYASIA_TAIL = re.compile(r"/\d{2}/[a-z0-9]+$", re.I)
_PLAYASIA_ID_TAIL = re.compile(r"^\d{2}$")
_PLAYASIA_ID_END = re.compile(r"^[a-z0-9]+$", re.I)

_NUUVEM_PRODUCT = re.compile(r"^https://(?:www\.)?nuuvem\.com/[^?#]+/p/[^?#]+", re.I)

_RECHARGE_PRODUCT = re.compile(
    r"^https://(?:www\.)?recharge\.com/en/[a-z]{2}/[a-z0-9][a-z0-9\-]*[a-z0-9](?:/.*)?$",
    re.I,
)
_RECHARGE_CATEGORY_SLUGS = frozenset(
    {
        "gaming",
        "entertainment",
        "payment-cards",
        "privacy-statement",
        "payment_cards",
    }
)

_TITLE_JUNK = re.compile(
    r"\.css\b|pacn\.ws|popup\.css|product[- ]filter|/assets/",
    re.I,
)


def _norm_url(url: str) -> str:
    return (url or "").strip().split("#", 1)[0].rstrip("/")


def _playasia_segments(url: str) -> list[str]:
    parts = [p for p in urlparse(url).path.split("/") if p]
    if parts and parts[0].lower() == "en":
        parts = parts[1:]
    return parts


_PLAYASIA_CAT_MID = frozenset({"00", "14"})


def _playasia_item_ok(url: str) -> bool:
    parts = _playasia_segments(url)
    if len(parts) != 3:
        return False
    if parts[1] in _PLAYASIA_CAT_MID:
        return False
    return bool(_PLAYASIA_ID_TAIL.fullmatch(parts[1]) and _PLAYASIA_ID_END.fullmatch(parts[2]))


def _playasia_category(url: str) -> bool:
    parts = _playasia_segments(url)
    if not parts:
        return True
    if len(parts) <= 2:
        return True
    if len(parts) >= 4:
        return bool(_PLAYASIA_ID_TAIL.fullmatch(parts[-2]) and _PLAYASIA_ID_END.fullmatch(parts[-1]))
    if len(parts) == 3:
        if parts[1] in _PLAYASIA_CAT_MID:
            return True
        return not _playasia_item_ok(url)
    return True


def _url_has_junk_part(url: str) -> bool:
    low = url.lower()
    path = urlparse(low).path
    if any(x in low for x in ("javascript:", "pacn.ws", "sort_by")):
        return True
    if ".css" in path or ".js" in path:
        return True
    if "/assets/" in path or "/cdn-cgi/" in path:
        return True
    if "/catalog/preorder/page/" in path or "/catalog/featured/page/" in path:
        return True
    for seg in ("/cart", "/login", "/account", "/search"):
        if re.search(re.escape(seg) + r"(?:/|$)", path):
            return True
    if "#" in url:
        return True
    return False


def junk_url_reason(url: str, *, site_id: str | None = None) -> str | None:
    """Return a short reason if URL must not be harvested/saved, else None."""
    raw = (url or "").strip()
    if not raw or not raw.startswith("http"):
        return None
    low = raw.lower()
    if _url_has_junk_part(raw):
        return "junk_part"
    if low.endswith((".css", ".js", ".png", ".jpg", ".svg", ".woff", ".woff2")):
        return "static_asset_ext"
    if "instant-gaming.com/en/search" in low and "-buy-" not in low:
        return "ig_search"
    sid = (site_id or "").lower()
    base = _norm_url(raw)

    if "play-asia.com" in low or sid == "playasia":
        if "play-asia.com" not in low:
            return None
        if not _PLAYASIA_TAIL.search(base):
            return "playasia_not_product"
        if _playasia_category(base):
            return "playasia_category"
        if not _playasia_item_ok(base):
            return "playasia_not_product"
        return None

    if "nuuvem.com" in low or sid == "nuuvem":
        if "nuuvem.com" not in low:
            return None
        if "assets.nuuvem.com" in low:
            return "nuuvem_asset"
        if not _NUUVEM_PRODUCT.match(base):
            return "nuuvem_not_product"
        return None

    if "recharge.com" in low or sid == "recharge":
        if "recharge.com" not in low:
            return None
        m = re.match(r"^https://(?:www\.)?recharge\.com/en/[a-z]{2}/([^/?#]+)", base, re.I)
        if not m:
            return "recharge_not_product"
        slug = m.group(1).lower().replace("_", "-")
        if slug in _RECHARGE_CATEGORY_SLUGS:
            return "recharge_category"
        if not _RECHARGE_PRODUCT.match(base):
            return "recharge_not_product"
        return None

    if sid == "offgamers" and "offgamers.com" not in low:
        return "offgamers_domain"
    if sid == "instant_gaming" and "-buy-" not in low:
        return "ig_not_product"

    if sid == "cdkeys":
        if "cjs-cdkeys.com" not in low and "cdkeys.com" not in low:
            return "cdkeys_domain"
        if "/categories/" in low or "/category/" in low:
            return "cdkeys_category"
        if any(x in low for x in ("/pages/about", "/pages/faq", "/pages/contact", "/policies")):
            return "cdkeys_nav"
        if "cjs-cdkeys.com" in low:
            if "/pages/Buy-" in low or "/products/" in low:
                return None
            if low.endswith(".html") and "/pages/" in low:
                return "cjs_not_product"
        return None

    if sid == "startselect" or "startselect.com" in low:
        if "startselect.com" not in low:
            return "startselect_domain"
        path = urlparse(low).path
        if "/gb-en" not in path and "/product/" not in path:
            return "startselect_not_gb"
        tail = [p for p in path.split("/") if p]
        if tail and tail[0] == "gb-en":
            tail = tail[1:]
        if not tail:
            return "startselect_hub"
        if tail[0] in {"cart", "login", "account", "help", "search", "customer"}:
            return "startselect_nav"
        if "/product/" in path:
            return None
        if tail[-1].isdigit():
            return None
        if len(tail) <= 2:
            return "startselect_category"
        if len(tail) == 3 and tail[-1] in {
            "gaming",
            "pc-games",
            "pre-orders",
            "gift-cards",
            "playstation",
            "xbox",
            "nintendo",
            "subscriptions",
            "game-points",
        }:
            return "startselect_category"
        return None

    if sid == "mmoga" or "mmoga.com" in low:
        if "mmoga.com" not in low:
            return None
        if "/content/" in low or "payment_methods" in low or low.endswith("/payment_methods.html"):
            return "mmoga_nav"
        leaf = low.rstrip("/").rsplit("/", 1)[-1]
        if leaf in {"bestseller.html", "popular-products.html", "search.html"}:
            return "mmoga_hub"
        if re.search(r"/payment_methods(?:/|$)", low):
            return "mmoga_nav"
        if not low.endswith(".html") and not re.search(r"/[A-Za-z0-9_\-]+/$", low):
            if "/Virtual-Goods" in low:
                return "mmoga_virtual_goods_hub"
        return None

    if sid == "seagm" or "seagm.com" in low:
        if "seagm.com" not in low:
            return None
        path = urlparse(low).path.strip("/")
        parts = [p for p in path.split("/") if p]
        if parts and re.match(r"^[a-z]{2}(-[a-z]{2})?$", parts[0]):
            parts = parts[1:]
        _seagm_hub = {
            "cd-key",
            "steam",
            "gift-card",
            "game-currency",
            "playstation-network-psn",
            "xbox-live-gift-card",
            "nintendo-eshop",
            "cart",
            "login",
            "search",
            "blog",
            "news",
            "help",
            "account",
        }
        if not parts:
            return "seagm_category"
        if len(parts) == 1 and parts[0] in _seagm_hub:
            return "seagm_category"
        if len(parts) == 2 and parts[-1] in _seagm_hub:
            return "seagm_category"
        return None

    if sid == "hrk" or "hrkgame.com" in low:
        if "hrkgame.com" not in low:
            return None
        if "/products/" in low and not low.endswith(".html"):
            return "hrk_listing_hub"
        if low.endswith(".html") and "/products/" not in low and "/en/" not in low:
            if "/content/" in low or "/page/" in low:
                return "hrk_nav"
        return None

    if sid == "offgamers" and "offgamers.com" in low:
        if "/search" in low or low.rstrip("/").endswith("/catalog"):
            return "offgamers_hub"
        path = urlparse(low).path.strip("/")
        parts = [p for p in path.split("/") if p]
        if parts and parts[0] in {"gb", "us", "sg", "my", "au", "ca"}:
            parts = parts[1:]
        if not parts:
            return "offgamers_hub"
        if parts[0] in {"catalog", "pre-order", "membership"}:
            return "offgamers_hub"
        if parts[0] == "game-cards" and len(parts) <= 2:
            return "offgamers_category"
        return None

    return None


def junk_catalog_reason(doc: dict, product_json: Path | None = None) -> str | None:
    """Return reason if an on-disk product.json row is junk."""
    name = doc.get("name") or ""
    url = doc.get("source_url") or ""
    path_blob = ""
    if product_json is not None:
        path_blob = " ".join(product_json.parts[-6:])
    blob = f"{name} {url} {path_blob}"
    if _TITLE_JUNK.search(blob):
        return "title_or_path_css"
    store = (doc.get("source_store") or doc.get("catalog_source") or "").lower()
    site_id = None
    if "play-asia" in url.lower() or "playasia" in store.replace(" ", "").replace("-", ""):
        site_id = "playasia"
    elif "nuuvem" in url.lower() or "nuuvem" in store:
        site_id = "nuuvem"
    elif "recharge.com" in url.lower() or "recharge" in store:
        site_id = "recharge"
    reason = junk_url_reason(url, site_id=site_id)
    if reason:
        return reason
    if name and re.fullmatch(r"[a-z0-9]{4,8}", name.strip(), re.I):
        if "play-asia.com" in url.lower() and reason is None:
            r2 = junk_url_reason(url, site_id="playasia")
            if r2:
                return r2
    return None