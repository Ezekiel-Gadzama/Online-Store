"""CLI arguments for CollectFilters."""
from __future__ import annotations

import argparse

from collect.filters import CollectFilters


def add_filter_arguments(parser: argparse.ArgumentParser) -> None:
    g = parser.add_argument_group("filters", "Marketplace-style filters (see collect/FILTERS.md)")
    g.add_argument(
        "--kind",
        default=None,
        help="digital, physical, or both. Env: CATALOG_KIND",
    )
    g.add_argument(
        "--sites",
        default=None,
        help="Comma-separated site ids. Env: COLLECT_SITES",
    )
    g.add_argument("--query", default=None, help="Search text. Env: COLLECT_QUERY")
    g.add_argument("--brand", default=None, help="Substring in name/brand. Env: COLLECT_BRAND")
    g.add_argument(
        "--brands",
        default=None,
        help="Comma-separated brand names (exact on brand field or in title). Env: COLLECT_BRANDS",
    )
    g.add_argument("--min-price-usd", type=float, default=None)
    g.add_argument("--max-price-usd", type=float, default=None)
    g.add_argument("--min-price-rub", type=float, default=None)
    g.add_argument("--max-price-rub", type=float, default=None)
    g.add_argument(
        "--min-rating",
        type=float,
        default=None,
        help="Minimum average stars 0–5 (e.g. 4). Env: COLLECT_MIN_RATING",
    )
    g.add_argument("--max-rating", type=float, default=None)
    g.add_argument(
        "--min-reviews",
        type=int,
        default=None,
        help="Minimum review/rating count. Env: COLLECT_MIN_REVIEWS",
    )
    g.add_argument("--max-reviews", type=int, default=None)
    g.add_argument(
        "--condition",
        default=None,
        help="new,used,refurbished,renewed,collectible (comma). Env: COLLECT_CONDITION",
    )
    g.add_argument("--in-stock-only", action="store_true", default=None)
    g.add_argument("--free-shipping-only", action="store_true", default=None)
    g.add_argument("--category", default=None, help="Category name contains. Env: COLLECT_CATEGORY")
    g.add_argument("--category-id", default=None, help="Marketplace category id. Env: COLLECT_CATEGORY_ID")
    g.add_argument("--color", default=None, help="Color contains. Env: COLLECT_COLOR")
    g.add_argument("--size", default=None, help="Size contains. Env: COLLECT_SIZE")
    g.add_argument("--seller", default=None, help="Seller name contains. Env: COLLECT_SELLER")
    g.add_argument(
        "--seller-id",
        default=None,
        help="Comma-separated seller ids. Env: COLLECT_SELLER_ID",
    )
    g.add_argument("--prime-only", action="store_true", default=None)
    g.add_argument("--on-sale-only", action="store_true", default=None)
    g.add_argument("--min-discount-percent", type=float, default=None)
    g.add_argument(
        "--sort",
        default=None,
        help="relevance, price_asc, price_desc, avg_review, newly_listed, best_seller. Env: COLLECT_SORT",
    )


def filters_from_args(args: argparse.Namespace) -> CollectFilters:
    def _get(name: str):
        return getattr(args, name.replace("-", "_"), None)

    return CollectFilters.from_values(
        kind=_get("kind"),
        sites=_get("sites"),
        brand=_get("brand"),
        brands=_get("brands"),
        min_price_usd=_get("min_price_usd"),
        max_price_usd=_get("max_price_usd"),
        min_price_rub=_get("min_price_rub"),
        max_price_rub=_get("max_price_rub"),
        query=_get("query"),
        min_rating=_get("min_rating"),
        max_rating=_get("max_rating"),
        min_reviews=_get("min_reviews"),
        max_reviews=_get("max_reviews"),
        condition=_get("condition"),
        in_stock_only=_get("in_stock_only"),
        free_shipping_only=_get("free_shipping_only"),
        category=_get("category"),
        category_id=_get("category_id"),
        color=_get("color"),
        size=_get("size"),
        seller=_get("seller"),
        seller_id=_get("seller_id"),
        prime_only=_get("prime_only"),
        on_sale_only=_get("on_sale_only"),
        min_discount_percent=_get("min_discount_percent"),
        sort=_get("sort"),
    )