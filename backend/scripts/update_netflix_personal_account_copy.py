#!/usr/bin/env python3
"""
Update Netflix subscription group: personal-account titles + Russian descriptions.

Run on the VPS (or anywhere with DB + Yandex settings), from backend/:

  python scripts/update_netflix_personal_account_copy.py --dry-run
  python scripts/update_netflix_personal_account_copy.py --apply --push-yandex

Optional: --store kateskate  (market_stores.name / slug, case-insensitive)
          --ids 12,34,56      (only these product ids)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_BACKEND = _SCRIPT_DIR.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.database import SessionLocal  # noqa: E402
from app import models  # noqa: E402
from netflix_personal_copy import plan_update  # noqa: E402


def _resolve_store_id(db, store_hint: str | None) -> int | None:
    if not store_hint or store_hint.strip().lower() in ("all", "*"):
        return None
    hint = store_hint.strip().lower()
    row = (
        db.query(models.MarketStore)
        .filter(models.MarketStore.name.ilike(f"%{hint}%"))
        .order_by(models.MarketStore.id.asc())
        .first()
    )
    return row.id if row else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Print changes only (default)")
    parser.add_argument("--apply", action="store_true", help="Write to database")
    parser.add_argument("--push-yandex", action="store_true", help="Push name/description to Yandex (needs --apply)")
    parser.add_argument("--store", default="easyplay", help="Filter by market_stores.name substring")
    parser.add_argument("--ids", default="", help="Comma-separated product ids")
    args = parser.parse_args()

    if args.push_yandex and not args.apply:
        print("--push-yandex requires --apply")
        return 2

    dry = not args.apply
    id_filter = None
    if args.ids.strip():
        id_filter = {int(x.strip()) for x in args.ids.split(",") if x.strip()}

    db = SessionLocal()
    try:
        store_id = _resolve_store_id(db, args.store)
        if args.store and store_id is None:
            print(f"No store matching {args.store!r}")
            return 1

        q = db.query(models.Product)
        if store_id is not None:
            q = q.filter(models.Product.store_id == store_id)
        if id_filter:
            q = q.filter(models.Product.id.in_(id_filter))

        products = q.order_by(models.Product.id.asc()).all()
        planned = []
        for p in products:
            plan = plan_update(p.name or "", p.description)
            if plan:
                planned.append((p, plan[0], plan[1]))

        if not planned:
            print("No Netflix subscription products matched (check --store / --ids).")
            return 0

        print(f"Matched {len(planned)} product(s){' (dry-run)' if dry else ''}:\n")
        for p, new_name, new_desc in planned:
            print(f"--- id={p.id} sku={p.yandex_market_sku}")
            print(f"OLD name: {p.name}")
            print(f"NEW name: {new_name}")
            print(f"NEW description ({len(new_desc)} chars):\n{new_desc[:400]}...")
            print()

        if dry:
            print("Dry-run only. Re-run with --apply [--push-yandex] to save.")
            return 0

        for p, new_name, new_desc in planned:
            p.name = new_name
            p.description = new_desc
            if isinstance(p.yandex_full_data, dict):
                p.yandex_full_data = {
                    **p.yandex_full_data,
                    "name": new_name,
                    "description": new_desc,
                }
            db.add(p)

        db.commit()
        print(f"Saved {len(planned)} product(s) in database.")

        if not args.push_yandex:
            return 0

        from app.services.yandex_api import YandexMarketAPI

        failed = 0
        for p, new_name, new_desc in planned:
            if not p.is_synced or not p.yandex_market_id:
                print(f"Skip Yandex push id={p.id}: not synced")
                continue
            api = YandexMarketAPI(business_id=p.business_id, db=db, store_id=p.store_id)
            try:
                api.update_product_name_description(
                    p, name=new_name, description=new_desc
                )
                print(f"Pushed id={p.id} sku={p.yandex_market_sku} to Yandex")
            except Exception as exc:
                failed += 1
                print(f"Yandex push FAILED id={p.id}: {exc}")

        if failed:
            print(f"{failed} Yandex push(es) failed.")
            return 1
        print("All Yandex pushes OK.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())