#!/usr/bin/env python3
"""Remove wrong pictures from supply-checkout test offers (DB, disk, Yandex)."""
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
_REMAP_INDEX = _SCRAPER / "state" / "data" / "supply_checkout_mrkt_remap.json"
_PRODUCTS_ROOT_FILE = _REPO / ".products_root"
_MEDIA = "media"

sys.path.insert(0, str(_BACKEND))
sys.path.insert(0, str(_SCRAPER))

from fix_supply_yandex_listings import (  # noqa: E402
    SUPPLY_OFFER_IDS,
    _config_for_sku,
    _dir_for_cfg,
    _fetch_cover_urls,
    _merge_disk_doc,
    _parameter_values,
)


def _products_dir() -> Path:
    if _PRODUCTS_ROOT_FILE.is_file():
        line = _PRODUCTS_ROOT_FILE.read_text(encoding="utf-8").splitlines()[0].strip()
        if line:
            return Path(line).expanduser()
    return _REPO / "products"


def _all_offer_ids() -> set[str]:
    ids = set(SUPPLY_OFFER_IDS)
    if _REMAP_INDEX.is_file():
        try:
            remap = json.loads(_REMAP_INDEX.read_text(encoding="utf-8"))
            ids.update(remap.keys())
            ids.update(v for v in remap.values() if v)
        except Exception:
            pass
    return ids


def _clear_catalog_media(products_root: Path, index: dict, *, dry: bool) -> int:
    n = 0
    for _sid, rel in index.items():
        d = products_root / rel.replace("/", "\\")
        pf = d / "product.json"
        if pf.is_file():
            try:
                doc = json.loads(pf.read_text(encoding="utf-8"))
            except Exception:
                doc = None
            if doc is not None:
                doc.pop("images", None)
                yo = doc.get("yandex_offer")
                if isinstance(yo, dict):
                    yo.pop("pictures", None)
                if not dry:
                    pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        media = d / _MEDIA
        if media.is_dir():
            for f in list(media.glob("cover*")) + list(media.glob("*.jpg")) + list(media.glob("*.png")):
                if dry:
                    print(f"DRY unlink catalog {f}")
                else:
                    try:
                        f.unlink()
                        n += 1
                    except Exception as exc:
                        print(f"unlink {f}: {exc}")
    return n


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--push-yandex", action="store_true")
    p.add_argument(
        "--replace-from-listings",
        action="store_true",
        help="After local clear, fetch cover from product.json URLs and push to Yandex",
    )
    p.add_argument("--store-id", type=int, default=1)
    args = p.parse_args()
    if args.push_yandex and not args.apply:
        print("--push-yandex requires --apply")
        return 2
    dry = not args.apply

    from app.database import SessionLocal
    from app import models
    from app.services.yandex_api import YandexMarketAPI

    offer_ids = _all_offer_ids()
    products_root = _products_dir()
    index: dict = {}
    cfg_by_store: dict = {}
    if _INDEX.is_file():
        index = json.loads(_INDEX.read_text(encoding="utf-8"))
    cfg_path = _SCRAPER / "config" / "supply_checkout_test_listings.json"
    if cfg_path.is_file():
        for row in json.loads(cfg_path.read_text(encoding="utf-8")).get("listings") or []:
            cfg_by_store[row["store_id"]] = row

    db = SessionLocal()
    try:
        store = db.query(models.MarketStore).filter(models.MarketStore.id == args.store_id).first()
        if not store:
            print(f"store_id {args.store_id} not found")
            return 1

        rows = (
            db.query(models.Product)
            .filter(
                models.Product.store_id == store.id,
                (
                    models.Product.yandex_market_sku.in_(list(offer_ids))
                    | models.Product.yandex_market_id.in_(list(offer_ids))
                ),
            )
            .all()
        )
        seen: set[int] = set()
        unique_rows = []
        for row in rows:
            if row.id in seen:
                continue
            seen.add(row.id)
            unique_rows.append(row)

        print(f"Clearing images for {len(unique_rows)} product(s)…")
        api = None
        if unique_rows and (args.push_yandex or args.replace_from_listings):
            api = YandexMarketAPI(
                business_id=unique_rows[0].business_id, db=db, store_id=store.id
            )

        for row in unique_rows:
            sku = row.yandex_market_sku or row.yandex_market_id or "?"
            yfd = dict(row.yandex_full_data or {})
            yfd.pop("pictures", None)
            yfd.pop("images", None)
            row.yandex_full_data = yfd
            if not dry:
                db.add(row)

            backend_media = _BACKEND / "media" / "supply_tests" / str(sku)
            if backend_media.is_dir():
                if dry:
                    print(f"DRY rm {backend_media}")
                else:
                    shutil.rmtree(backend_media, ignore_errors=True)

            print(f"{'DRY' if dry else 'CLEAR'} {sku} ({row.name[:50] if row.name else ''})")

            cfg_row = _config_for_sku(sku, cfg_by_store)
            product_dir = _dir_for_cfg(cfg_row, index, products_root) or (
                products_root / "_repair_tmp" / sku
            )
            if args.replace_from_listings and not dry and api:
                doc = _merge_disk_doc(
                    {"name": row.name or sku, "yandex_offer": {"shopSku": sku}},
                    product_dir if product_dir.is_dir() else None,
                )
                if cfg_row.get("display_name"):
                    doc["name"] = cfg_row["display_name"]
                listing_url = cfg_row.get("url") or doc.get("source_url") or ""
                product_dir.mkdir(parents=True, exist_ok=True)
                pics = _fetch_cover_urls(
                    doc, product_dir, cfg_row=cfg_row, listing_url=listing_url
                )
                if pics:
                    row.yandex_full_data = {**yfd, "pictures": pics}
                    db.add(row)
                    try:
                        api.update_product_pictures(row, pics)
                        params = _parameter_values(doc)
                        api._update_offer_card_content(
                            [
                                {
                                    "offerId": sku,
                                    "categoryId": 70301474,
                                    "parameterValues": params,
                                }
                            ]
                        )
                        print(f"  Yandex listing image OK {sku} ({len(pics)} url)")
                    except Exception as exc:
                        print(f"  Yandex replace FAIL {sku}: {exc}")
                else:
                    print(f"  no listing image found for {sku}")
            elif args.push_yandex and api and not dry and not args.replace_from_listings:
                try:
                    api.clear_product_pictures(row)
                    print(f"  Yandex pictures cleared {sku}")
                except Exception as exc:
                    print(f"  Yandex clear FAIL {sku}: {exc}")

        cleared_files = _clear_catalog_media(products_root, index, dry=dry)
        if not dry:
            db.commit()
        print(f"Done. DB rows={len(unique_rows)}, catalog media files removed≈{cleared_files}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())