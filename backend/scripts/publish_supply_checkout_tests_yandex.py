"""Import supply checkout test product.json rows into DB and create/update on Yandex.

Reads scripts/product_scraper/state/data/supply_checkout_test_paths.json (from upsert script).

Pictures must be public HTTPS URLs — set PUBLIC_URL in .env to a host Yandex can reach
(production API URL), and ensure /api/media/files/... serves copied images.

  cd backend
  python scripts/publish_supply_checkout_tests_yandex.py --dry-run
  python scripts/publish_supply_checkout_tests_yandex.py --apply --store-id 1 --push-yandex
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent
_BACKEND = _SCRIPT.parent
_REPO = _BACKEND.parent
_SCRAPER = _REPO / "scripts" / "product_scraper"
_INDEX = _SCRAPER / "state" / "data" / "supply_checkout_test_paths.json"
_PRODUCTS_ROOT_FILE = _REPO / ".products_root"

sys.path.insert(0, str(_BACKEND))
sys.path.insert(0, str(_SCRAPER))


def _products_dir() -> Path:
    if _PRODUCTS_ROOT_FILE.is_file():
        line = _PRODUCTS_ROOT_FILE.read_text(encoding="utf-8").splitlines()[0].strip()
        if line:
            return Path(line).expanduser()
    return _REPO / "products"


def _public_media_urls(product_dir: Path, rel_paths: list[str], sku: str) -> list[str]:
    from app.config import settings

    base = (settings.PUBLIC_URL or "").rstrip("/")
    if not base:
        return []
    media_backend = _BACKEND / "media" / "supply_tests" / sku
    media_backend.mkdir(parents=True, exist_ok=True)
    urls: list[str] = []
    for rel in rel_paths:
        if not rel or not isinstance(rel, str):
            continue
        rel = rel.replace("\\", "/")
        if rel.startswith("media/"):
            rel = rel[len("media/") :]
        src = product_dir / "media" / rel
        if not src.is_file():
            src = product_dir / rel
        if not src.is_file():
            continue
        dest = media_backend / src.name
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dest)
        rel_path = f"supply_tests/{sku}/{src.name}"
        urls.append(f"{base}/api/media/files/{rel_path}")
    return urls


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Print actions only")
    parser.add_argument("--apply", action="store_true", help="Write DB")
    parser.add_argument("--push-yandex", action="store_true")
    parser.add_argument("--store-id", type=int, required=True)
    parser.add_argument("--business-id", type=int, default=None, help="Defaults from store owner")
    args = parser.parse_args()
    if args.push_yandex and not args.apply:
        print("--push-yandex requires --apply")
        return 2
    if not _INDEX.is_file():
        print(f"Missing index. Run: python scripts/product_scraper/dev/upsert_supply_checkout_tests.py")
        print(_INDEX)
        return 1

    index = json.loads(_INDEX.read_text(encoding="utf-8"))
    products_root = _products_dir()
    dry = not args.apply

    from app.database import SessionLocal
    from app import models
    from app.services.yandex_api import YandexMarketAPI

    db = SessionLocal()
    try:
        store = db.query(models.MarketStore).filter(models.MarketStore.id == args.store_id).first()
        if not store:
            print(f"store_id {args.store_id} not found")
            return 1
        business_id = args.business_id or store.owner_id

        touched = []
        for store_id, rel in sorted(index.items()):
            product_dir = products_root / rel.replace("/", "\\")
            pf = product_dir / "product.json"
            if not pf.is_file():
                print(f"SKIP missing {pf}")
                continue
            doc = json.loads(pf.read_text(encoding="utf-8"))
            yo = doc.get("yandex_offer") or {}
            legacy_sku = yo.get("shopSku") or f"supply-test-{store_id}"
            row = (
                db.query(models.Product)
                .filter(
                    models.Product.store_id == store.id,
                    models.Product.yandex_market_sku == legacy_sku,
                )
                .first()
            )
            if row and row.yandex_market_sku:
                sku = row.yandex_market_sku
            elif legacy_sku.upper().startswith("MRKT-"):
                sku = legacy_sku
            else:
                from app.services.mrkt_offer_id import allocate_mrkt_offer_id

                sku = allocate_mrkt_offer_id(db, business_id)
                yo["shopSku"] = sku
            name = doc.get("name") or sku
            price = float(
                doc.get("yandex_selling_price_rub")
                or (yo.get("price") or {}).get("value")
                or 499
            )
            pics = _public_media_urls(product_dir, doc.get("images") or yo.get("pictures") or [], sku)
            from yandex_buyer_text import build_yandex_market_description, strip_urls_for_yandex

            description = (
                doc.get("yandex_market_description")
                or build_yandex_market_description(doc)
                or strip_urls_for_yandex(yo.get("description") or "")
                or name
            )

            print(f"{'DRY' if dry else 'APPLY'} {store_id} sku={sku} price={price} pics={len(pics)}")

            if dry:
                continue

            if not row:
                row = (
                    db.query(models.Product)
                    .filter(
                        models.Product.store_id == store.id,
                        models.Product.yandex_market_sku == sku,
                    )
                    .first()
                )
            yandex_full = {
                **yo,
                "offerId": sku,
                "shopSku": sku,
                "name": name,
                "description": description,
                "pictures": pics,
                "basicPrice": {"value": price, "currencyId": "RUR"},
                "downloadable": True,
                "model": "DBS",
                "vat": yo.get("vat") or "NOT_APPLICABLE",
            }
            if doc.get("yandex_category_id"):
                yandex_full["marketCategoryId"] = doc["yandex_category_id"]

            if not row:
                row = models.Product(
                    business_id=business_id,
                    store_id=store.id,
                    name=name,
                    description=description,
                    cost_price=max(price * 0.65, 10),
                    selling_price=price,
                    yandex_market_sku=sku,
                    yandex_market_id=sku,
                    product_type=models.ProductType.DIGITAL,
                    yandex_model="DBS",
                    is_synced=False,
                    fulfillment_mode="supply_auto",
                    supply_offers=doc.get("purchase_links") or [],
                    yandex_full_data=yandex_full,
                    yandex_category_id=doc.get("yandex_category_id"),
                )
                db.add(row)
            else:
                row.name = name
                row.description = description
                row.selling_price = price
                row.cost_price = max(price * 0.65, 10)
                row.fulfillment_mode = "supply_auto"
                row.supply_offers = doc.get("purchase_links") or []
                row.yandex_full_data = yandex_full

            db.flush()
            touched.append((row, store_id))

        if dry:
            return 0

        db.commit()
        print(f"Saved {len(touched)} product(s) in DB")

        if not args.push_yandex:
            return 0

        failed = 0
        for row, sid in touched:
            api = YandexMarketAPI(business_id=row.business_id, db=db, store_id=store.id)
            try:
                api.create_product(row)
                row.is_synced = True
                db.add(row)
                print(f"Yandex OK {sid} sku={row.yandex_market_sku}")
            except Exception as exc:
                failed += 1
                print(f"Yandex FAIL {sid}: {exc}")
        db.commit()
        return 1 if failed else 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())