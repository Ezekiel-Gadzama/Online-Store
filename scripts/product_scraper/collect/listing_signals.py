"""Normalized listing fields used by CollectFilters (when scrapers provide them)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ListingSignals:
    name: str = ""
    brand: str | None = None
    series: str | None = None
    catalog_kind: str = "digital"
    price_usd: float | None = None
    price_rub: float | None = None
    rating: float | None = None
    review_count: int | None = None
    condition: str | None = None
    in_stock: bool | None = None
    free_shipping: bool | None = None
    category: str | None = None
    category_id: str | None = None
    color: str | None = None
    size: str | None = None
    seller: str | None = None
    seller_id: str | None = None
    prime_eligible: bool | None = None
    on_sale: bool | None = None
    discount_percent: float | None = None

    @classmethod
    def from_mapping(cls, hit: dict[str, Any], **defaults: Any) -> ListingSignals:
        def _pick(*keys: str) -> Any:
            for k in keys:
                if k in hit and hit[k] is not None:
                    return hit[k]
            return None

        rating = _pick("rating", "stars", "avg_rating", "average_rating")
        reviews = _pick("review_count", "reviews", "ratings_count", "rating_count")
        return cls(
            name=str(_pick("name", "title") or defaults.get("name", "")),
            brand=_pick("brand", "vendor"),
            series=defaults.get("series"),
            catalog_kind=str(defaults.get("catalog_kind", "digital")),
            price_usd=defaults.get("price_usd"),
            price_rub=defaults.get("price_rub"),
            rating=float(rating) if rating is not None else None,
            review_count=int(reviews) if reviews is not None else None,
            condition=_pick("condition", "product_condition"),
            in_stock=_pick("in_stock", "inStock", "available"),
            free_shipping=_pick("free_shipping", "freeShipping"),
            category=_pick("category", "category_name"),
            category_id=_pick("category_id", "categoryId"),
            color=_pick("color", "colour"),
            size=_pick("size"),
            seller=_pick("seller", "seller_name", "shop"),
            seller_id=_pick("seller_id", "sellerId"),
            prime_eligible=_pick("prime", "is_prime", "prime_eligible"),
            on_sale=_pick("on_sale", "onSale", "deal"),
            discount_percent=_pick("discount_percent", "discountPercent"),
        )