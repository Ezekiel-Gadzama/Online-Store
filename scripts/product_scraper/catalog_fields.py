"""Generic catalog fields on product.json (source-agnostic names + legacy aliases)."""
from __future__ import annotations

import datetime
import re
from urllib.parse import urlparse

_ENEBA_HOST = re.compile(r"(^|\.)eneba\.com$", re.I)


def _url_is_eneba(url: str | None) -> bool:
    if not url:
        return False
    try:
        host = (urlparse(url.strip()).netloc or "").lower()
    except Exception:
        return False
    return bool(_ENEBA_HOST.search(host))


def has_eneba_link(doc: dict) -> bool:
    """True when product.json references an Eneba listing anywhere."""
    if doc.get("eneba_url") or doc.get("eneba_slug"):
        return True
    if _url_is_eneba(doc.get("source_url")):
        return True
    store = (doc.get("source_store") or doc.get("catalog_source") or "").strip().lower()
    if store == "eneba" and doc.get("source_url"):
        return True
    for link in doc.get("purchase_links") or []:
        if not isinstance(link, dict):
            continue
        if (link.get("store") or "").strip().lower() == "eneba":
            return True
        if _url_is_eneba(link.get("url")):
            return True
    return False


_WB_STUB_MARK = "wildberriesdetailaspx"


def is_wildberries_stub_listing(doc: dict) -> bool:
    """True for placeholder Wildberries discovery rows (no real WB product id)."""
    key = (doc.get("unique_key") or "").lower()
    if _WB_STUB_MARK in key:
        return True
    yo = doc.get("yandex_offer")
    if isinstance(yo, dict):
        sku = (yo.get("shopSku") or "").lower()
        if _WB_STUB_MARK in sku:
            return True
    return False


def eneba_listing_url(doc: dict) -> str | None:
    """Best Eneba PDP URL for supply checkout / scraping."""
    for key in ("eneba_url", "source_url"):
        u = (doc.get(key) or "").strip()
        if _url_is_eneba(u):
            return u
    slug = (doc.get("eneba_slug") or doc.get("source_slug") or "").strip().strip("/")
    if slug:
        return f"https://www.eneba.com/us/{slug}"
    for link in doc.get("purchase_links") or []:
        if not isinstance(link, dict):
            continue
        if (link.get("store") or "").strip().lower() != "eneba":
            continue
        u = (link.get("url") or "").strip()
        if _url_is_eneba(u):
            return u
    for link in doc.get("purchase_links") or []:
        if not isinstance(link, dict):
            continue
        u = (link.get("url") or "").strip()
        if _url_is_eneba(u):
            return u
    return None


def apply_eneba_checkout_pricing(doc: dict, checkout_total_rub: float, *, markup: float = 1.5) -> dict:
    """Write checkout cost + Yandex selling price (cost * markup) into product.json fields."""
    cost = round(float(checkout_total_rub), 2)
    sell = round(cost * float(markup), 2)
    before = {
        "yandex_selling_price_rub": doc.get("yandex_selling_price_rub"),
        "eneba_checkout_total_rub": doc.get("eneba_checkout_total_rub"),
        "cost_rub": doc.get("cost_rub"),
    }
    doc["eneba_checkout_total_rub"] = cost
    doc["cost_rub"] = cost
    doc["yandex_selling_price_rub"] = sell
    doc["price_basis"] = "eneba_checkout_probe"
    doc["eneba_checkout_probed_at"] = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    yo = doc.setdefault("yandex_offer", {})
    if isinstance(yo, dict):
        yo["price"] = {"value": sell, "currencyId": "RUR"}
    return before


def primary_listing(doc: dict) -> tuple[str | None, str | None, float | None, str]:
    store = (
        doc.get("source_store")
        or doc.get("catalog_source")
        or ("Eneba" if doc.get("eneba_url") else "Primary")
    )
    url = doc.get("source_url") or doc.get("eneba_url")
    price = doc.get("source_price_usd")
    if price is None:
        price = doc.get("eneba_price_usd")
    name = doc.get("name") or ""
    return store, url, price, name


def attach_source_fields(
    doc: dict,
    *,
    store: str,
    url: str | None,
    slug: str | None,
    price_usd: float | None,
    catalog_kind: str = "digital",
) -> None:
    doc["catalog_kind"] = catalog_kind
    doc["source_store"] = store
    doc["source_url"] = url
    doc["source_slug"] = slug
    doc["source_price_usd"] = price_usd
    if store.lower() == "eneba":
        doc["eneba_url"] = url
        doc["eneba_slug"] = slug
        doc["eneba_price_usd"] = price_usd
