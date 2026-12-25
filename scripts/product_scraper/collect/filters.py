"""Shared scrape filters — marketplace-style (price, ratings, reviews, facets).

When a filter is set and the listing has no value for that field, the listing is
rejected (strict). Scrapers pass fields via ListingSignals as they gain them.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from collect.listing_signals import ListingSignals


def _parse_kinds(raw: str | None) -> frozenset[str]:
    if not raw:
        raw = os.environ.get("CATALOG_KIND", "digital")
    parts = [p.strip().lower() for p in str(raw).replace(",", " ").split() if p.strip()]
    if not parts or parts == ["both"]:
        return frozenset({"digital", "physical"})
    out = set()
    for p in parts:
        if p in ("digital", "physical"):
            out.add(p)
    return frozenset(out or {"digital"})


def _parse_csv_set(raw: str | None, env_key: str | None = None) -> frozenset[str] | None:
    text = raw
    if text is None and env_key:
        text = os.environ.get(env_key)
    if not text:
        return None
    items = {s.strip().lower() for s in str(text).split(",") if s.strip()}
    return frozenset(items) if items else None


def _bool_flag(val: bool | None, env_key: str) -> bool:
    if val is True:
        return True
    raw = os.environ.get(env_key, "").strip().lower()
    return raw in ("1", "true", "yes", "on")


def _int_or_env(val: int | None, env_key: str) -> int | None:
    if val is not None:
        return int(val)
    raw = os.environ.get(env_key)
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _float_or_env(val: float | None, env_key: str) -> float | None:
    if val is not None:
        return float(val)
    raw = os.environ.get(env_key)
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except ValueError:
        return None


@dataclass
class CollectFilters:
    catalog_kinds: frozenset[str] = field(default_factory=lambda: frozenset({"digital"}))
    site_ids: frozenset[str] | None = None
    brand: str | None = None
    brands: frozenset[str] | None = None
    min_price_usd: float | None = None
    max_price_usd: float | None = None
    min_price_rub: float | None = None
    max_price_rub: float | None = None
    query: str | None = None
    min_rating: float | None = None
    max_rating: float | None = None
    min_reviews: int | None = None
    max_reviews: int | None = None
    conditions: frozenset[str] | None = None
    in_stock_only: bool = False
    free_shipping_only: bool = False
    category_contains: str | None = None
    category_id: str | None = None
    color_contains: str | None = None
    size_contains: str | None = None
    seller_contains: str | None = None
    seller_ids: frozenset[str] | None = None
    prime_only: bool = False
    on_sale_only: bool = False
    min_discount_percent: float | None = None
    sort: str | None = None

    @classmethod
    def from_values(cls, **kwargs) -> CollectFilters:
        kind = kwargs.get("kind")
        sites = kwargs.get("sites")
        site_set = _parse_csv_set(sites, "COLLECT_SITES")
        conditions = _parse_csv_set(kwargs.get("condition"), "COLLECT_CONDITION")
        brands = _parse_csv_set(kwargs.get("brands"), "COLLECT_BRANDS")
        seller_ids = _parse_csv_set(kwargs.get("seller_id"), "COLLECT_SELLER_ID")
        return cls(
            catalog_kinds=_parse_kinds(kind),
            site_ids=site_set,
            brand=(kwargs.get("brand") or os.environ.get("COLLECT_BRAND") or None),
            brands=brands,
            min_price_usd=_float_or_env(kwargs.get("min_price_usd"), "COLLECT_MIN_PRICE_USD"),
            max_price_usd=_float_or_env(kwargs.get("max_price_usd"), "COLLECT_MAX_PRICE_USD"),
            min_price_rub=_float_or_env(kwargs.get("min_price_rub"), "COLLECT_MIN_PRICE_RUB"),
            max_price_rub=_float_or_env(kwargs.get("max_price_rub"), "COLLECT_MAX_PRICE_RUB"),
            query=(kwargs.get("query") or os.environ.get("COLLECT_QUERY") or None),
            min_rating=_float_or_env(kwargs.get("min_rating"), "COLLECT_MIN_RATING"),
            max_rating=_float_or_env(kwargs.get("max_rating"), "COLLECT_MAX_RATING"),
            min_reviews=_int_or_env(kwargs.get("min_reviews"), "COLLECT_MIN_REVIEWS"),
            max_reviews=_int_or_env(kwargs.get("max_reviews"), "COLLECT_MAX_REVIEWS"),
            conditions=conditions,
            in_stock_only=_bool_flag(kwargs.get("in_stock_only"), "COLLECT_IN_STOCK_ONLY"),
            free_shipping_only=_bool_flag(
                kwargs.get("free_shipping_only"), "COLLECT_FREE_SHIPPING_ONLY"
            ),
            category_contains=(
                kwargs.get("category") or os.environ.get("COLLECT_CATEGORY") or None
            ),
            category_id=(
                kwargs.get("category_id") or os.environ.get("COLLECT_CATEGORY_ID") or None
            ),
            color_contains=(kwargs.get("color") or os.environ.get("COLLECT_COLOR") or None),
            size_contains=(kwargs.get("size") or os.environ.get("COLLECT_SIZE") or None),
            seller_contains=(kwargs.get("seller") or os.environ.get("COLLECT_SELLER") or None),
            seller_ids=seller_ids,
            prime_only=_bool_flag(kwargs.get("prime_only"), "COLLECT_PRIME_ONLY"),
            on_sale_only=_bool_flag(kwargs.get("on_sale_only"), "COLLECT_ON_SALE_ONLY"),
            min_discount_percent=_float_or_env(
                kwargs.get("min_discount_percent"), "COLLECT_MIN_DISCOUNT_PERCENT"
            ),
            sort=(kwargs.get("sort") or os.environ.get("COLLECT_SORT") or None),
        )

    def allows_site(self, site_id: str) -> bool:
        if not self.site_ids:
            return True
        return site_id.strip().lower() in self.site_ids

    def allows_kind(self, kind: str) -> bool:
        k = (kind or "digital").strip().lower()
        return k in self.catalog_kinds

    def primary_catalog_kind(self, site_default: str = "digital") -> str:
        if len(self.catalog_kinds) == 1:
            return next(iter(self.catalog_kinds))
        return (site_default or "digital").strip().lower()

    def _contains(self, needle: str | None, hay: str | None) -> bool:
        if not needle:
            return True
        if not hay:
            return False
        return needle.strip().lower() in hay.lower()

    def match_listing(self, signals: ListingSignals | None = None, **kwargs) -> bool:
        if signals is None:
            signals = ListingSignals(**kwargs)
        else:
            for k, v in kwargs.items():
                if hasattr(signals, k) and v is not None:
                    setattr(signals, k, v)

        if not self.allows_kind(signals.catalog_kind):
            return False

        if self.brand:
            hay = " ".join(x for x in (signals.name, signals.brand, signals.series) if x)
            if self.brand.strip().lower() not in hay.lower():
                return False

        if self.brands:
            lb = (signals.brand or "").strip().lower()
            if not lb or lb not in self.brands:
                name_l = signals.name.lower()
                if not any(b in name_l for b in self.brands):
                    return False

        for lo, val, hi in (
            (self.min_price_usd, signals.price_usd, self.max_price_usd),
            (self.min_price_rub, signals.price_rub, self.max_price_rub),
        ):
            if lo is not None:
                if val is None or val < lo:
                    return False
            if hi is not None:
                if val is None or val > hi:
                    return False

        if self.min_rating is not None:
            if signals.rating is None or signals.rating < self.min_rating:
                return False
        if self.max_rating is not None:
            if signals.rating is None or signals.rating > self.max_rating:
                return False

        if self.min_reviews is not None:
            if signals.review_count is None or signals.review_count < self.min_reviews:
                return False
        if self.max_reviews is not None:
            if signals.review_count is None or signals.review_count > self.max_reviews:
                return False

        if self.conditions:
            c = (signals.condition or "").strip().lower()
            if not c or c not in self.conditions:
                return False

        if self.in_stock_only:
            if signals.in_stock is not True:
                return False
        if self.free_shipping_only:
            if signals.free_shipping is not True:
                return False
        if self.prime_only:
            if signals.prime_eligible is not True:
                return False
        if self.on_sale_only:
            if signals.on_sale is not True:
                return False
        if self.min_discount_percent is not None:
            if signals.discount_percent is None or signals.discount_percent < self.min_discount_percent:
                return False

        if not self._contains(self.category_contains, signals.category):
            return False
        if self.category_id:
            cid = (signals.category_id or "").strip().lower()
            if cid != self.category_id.strip().lower():
                return False
        if not self._contains(self.color_contains, signals.color):
            return False
        if not self._contains(self.size_contains, signals.size):
            return False
        if not self._contains(self.seller_contains, signals.seller):
            return False
        if self.seller_ids:
            sid = (signals.seller_id or "").strip().lower()
            if not sid or sid not in self.seller_ids:
                return False

        return True

    def summary(self) -> str:
        sites = ",".join(sorted(self.site_ids)) if self.site_ids else "all"
        kinds = ",".join(sorted(self.catalog_kinds))
        parts = [f"kinds={kinds}", f"sites={sites}"]
        for label, val in (
            ("brand", self.brand),
            ("min_usd", self.min_price_usd),
            ("max_usd", self.max_price_usd),
            ("min_rub", self.min_price_rub),
            ("max_rub", self.max_price_rub),
            ("min_rating", self.min_rating),
            ("min_reviews", self.min_reviews),
            ("category", self.category_contains),
            ("color", self.color_contains),
            ("size", self.size_contains),
            ("query", self.query),
            ("sort", self.sort),
        ):
            if val is not None and val != "":
                parts.append(f"{label}={val!r}" if isinstance(val, str) else f"{label}={val}")
        if self.brands:
            parts.append(f"brands={','.join(sorted(self.brands))}")
        if self.conditions:
            parts.append(f"condition={','.join(sorted(self.conditions))}")
        for flag, name in (
            (self.in_stock_only, "in_stock"),
            (self.free_shipping_only, "free_ship"),
            (self.prime_only, "prime"),
            (self.on_sale_only, "on_sale"),
        ):
            if flag:
                parts.append(name)
        if self.min_discount_percent is not None:
            parts.append(f"min_disc%={self.min_discount_percent}")
        return " | ".join(parts)

    def active_filter_ids(self) -> list[str]:
        """Ids for which a constraint is set (see marketplace_filter_vocabulary.json)."""
        ids: list[str] = []
        if len(self.catalog_kinds) < 2:
            ids.append("catalog_kind")
        if self.site_ids:
            ids.append("site_ids")
        if self.query:
            ids.append("query")
        if self.brand:
            ids.append("brand")
        if self.brands:
            ids.append("brands")
        if self.min_price_usd is not None or self.max_price_usd is not None:
            ids.append("price_usd")
        if self.min_price_rub is not None or self.max_price_rub is not None:
            ids.append("price_rub")
        if self.min_rating is not None or self.max_rating is not None:
            ids.append("rating")
        if self.min_reviews is not None or self.max_reviews is not None:
            ids.append("reviews")
        if self.conditions:
            ids.append("condition")
        if self.in_stock_only:
            ids.append("in_stock_only")
        if self.free_shipping_only:
            ids.append("free_shipping_only")
        if self.category_contains or self.category_id:
            ids.append("category")
        if self.color_contains:
            ids.append("color")
        if self.size_contains:
            ids.append("size")
        if self.seller_contains or self.seller_ids:
            ids.append("seller")
        if self.prime_only:
            ids.append("prime_only")
        if self.on_sale_only or self.min_discount_percent is not None:
            ids.append("deals")
        if self.sort:
            ids.append("sort")
        return ids


def site_supported_kinds(site_row: dict) -> frozenset[str]:
    raw = site_row.get("catalog_kinds") or site_row.get("supported_kinds")
    if isinstance(raw, list) and raw:
        return frozenset(str(x).lower() for x in raw)
    kind = str(site_row.get("catalog_kind") or "digital").lower()
    if kind == "both":
        return frozenset({"digital", "physical"})
    return frozenset({kind})


def site_supported_filters(site_row: dict) -> frozenset[str]:
    raw = site_row.get("supported_filters")
    if isinstance(raw, list) and raw:
        return frozenset(str(x) for x in raw)
    return frozenset(
        {
            "catalog_kind",
            "site_ids",
            "query",
            "brand",
            "price_usd",
            "price_rub",
        }
    )


_FILTER_ALIAS = {
    "rating": ("min_rating", "max_rating"),
    "reviews": ("min_reviews", "max_reviews"),
    "price_usd": ("min_price_usd", "max_price_usd", "price_usd"),
    "price_rub": ("min_price_rub", "max_price_rub", "price_rub"),
    "deals": ("on_sale_only", "min_discount_percent"),
    "category": ("category", "category_id"),
    "seller": ("seller", "seller_id"),
}


def site_honors_filters(site_row: dict, filters: CollectFilters | None) -> bool:
    """Whether site claims it can supply fields for active filters."""
    if filters is None:
        return True
    supported = site_supported_filters(site_row)
    for fid in filters.active_filter_ids():
        if fid in ("site_ids", "catalog_kind", "query", "brand", "sort"):
            continue
        if fid in supported:
            continue
        aliases = _FILTER_ALIAS.get(fid, ())
        if any(a in supported for a in aliases):
            continue
        return False
    return True


def site_matches_filters(site_row: dict, filters: CollectFilters | None) -> bool:
    if filters is None:
        return True
    sid = str(site_row.get("id", "")).lower()
    if not filters.allows_site(sid):
        return False
    supported = site_supported_kinds(site_row)
    return bool(supported & filters.catalog_kinds)