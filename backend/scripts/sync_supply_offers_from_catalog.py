"""Copy purchase_links + source_url from catalog product.json into Product.supply_offers.

Match on yandex_market_sku or name. Does not commit secrets.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SCRAPER = REPO / "scripts" / "product_scraper"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRAPER))

from app.database import SessionLocal
from app import models
from app.supply.offers import store_id_from_url


def _offers_from_doc(doc: dict) -> list[dict]:
    rows = []
    seen = set()
    source = (doc.get("source_url") or "").split("#")[0]
    if source.startswith("http"):
        seen.add((source, None))
        row = {
            "store": store_id_from_url(source),
            "url": source,
            "price_rub": doc.get("cost_rub") or doc.get("yandex_selling_price_rub"),
            "name": doc.get("name"),
        }
        pa = doc.get("purchasable_amount")
        if isinstance(pa, dict):
            row["purchasable_amount"] = pa
        rows.append(row)
    for link in doc.get("purchase_links") or []:
        if not isinstance(link, dict):
            continue
        url = (link.get("url") or "").strip()
        if not url:
            continue
        offer_id = link.get("offer_id")
        dedup_key = (url, offer_id)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        row = {
            "store": store_id_from_url(url),
            "url": url,
            "price_rub": link.get("price_rub"),
            "name": link.get("name") or link.get("store"),
        }
        if offer_id:
            row["offer_id"] = offer_id
        if isinstance(link.get("purchasable_amount"), dict):
            row["purchasable_amount"] = link["purchasable_amount"]
        elif isinstance(doc.get("purchasable_amount"), dict):
            row["purchasable_amount"] = doc["purchasable_amount"]
        rows.append(row)
    # Eneba-first (cheapest within eneba), then other stores by price.
    rows.sort(
        key=lambda r: (
            (r.get("store") or "").lower() != "eneba",
            r.get("price_rub") is None,
            r.get("price_rub") or 10**12,
        )
    )
    return rows


def main() -> None:
    from paths import iter_product_json_files

    by_name: dict[str, list[dict]] = {}
    by_sku: dict[str, list[dict]] = {}
    for path in iter_product_json_files():
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        offers = _offers_from_doc(doc)
        if not offers:
            continue
        name = (doc.get("name") or "").strip().lower()
        if name:
            by_name[name] = offers
        sku = doc.get("yandex_offer") or {}
        shop = sku.get("shopSku") if isinstance(sku, dict) else None
        if shop:
            by_sku[str(shop)] = offers

    db = SessionLocal()
    updated = 0
    try:
        products = db.query(models.Product).filter(models.Product.product_type == models.ProductType.DIGITAL).all()
        for product in products:
            offers = None
            if product.yandex_market_sku and product.yandex_market_sku in by_sku:
                offers = by_sku[product.yandex_market_sku]
            else:
                offers = by_name.get((product.name or "").strip().lower())
            if not offers:
                continue
            product.supply_offers = offers
            if not product.supplier_url:
                product.supplier_url = offers[0]["url"]
                product.supplier_name = offers[0].get("store")
            updated += 1
        db.commit()
    finally:
        db.close()
    print(f"supply offers synced onto {updated} products")


if __name__ == "__main__":
    main()
