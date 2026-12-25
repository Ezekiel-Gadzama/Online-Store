"""When saved links are exhausted, ask the scraper crossref search for more URLs."""
from __future__ import annotations

import sys
from pathlib import Path

from app.supply.logging_util import log_event
from app.supply.offers import SupplyOffer, store_id_from_url

_SCRAPER = Path(__file__).resolve().parents[3] / "scripts" / "product_scraper"


def search_more_offers(product) -> list[SupplyOffer]:
    if not _SCRAPER.is_dir():
        return []
    if str(_SCRAPER) not in sys.path:
        sys.path.insert(0, str(_SCRAPER))
    query = (product.name or "").strip()
    if not query:
        return []
    try:
        import crossref  # type: ignore
    except Exception as exc:
        log_event(f"crossref import failed: {exc}")
        return []
    try:
        links = crossref.crossref_product({"name": query, "game": query})
    except Exception as exc:
        log_event(f"crossref search failed: {exc}")
        return []
    out: list[SupplyOffer] = []
    for item in links or []:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        try:
            price = float(item["price_rub"]) if item.get("price_rub") is not None else None
        except (TypeError, ValueError):
            price = None
        out.append(
            SupplyOffer(
                store=store_id_from_url(item["url"]),
                url=item["url"],
                price_rub=price,
                name=item.get("name"),
            )
        )
    out.sort(key=lambda o: (o.price_rub is None, o.price_rub or 10**12))
    return out
