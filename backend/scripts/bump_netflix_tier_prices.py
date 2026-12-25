"""Increase Netflix 4K / 1080p / 720p subscription selling prices and push to Yandex."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from sqlalchemy import or_

from app.database import SessionLocal
from app import models
from app.services.yandex_api import YandexMarketAPI
from netflix_personal_copy import in_netflix_subscription_group, _tier_from_name  # noqa: SLF001

TIER_LABELS = {"premium": "4K", "standard": "1080p", "basic": "720p"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delta", type=float, default=200.0, help="Rubles to add to selling_price")
    parser.add_argument("--store", default="easyplay", help="Substring in market_stores.name")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.dry_run and not args.apply:
        print("Pass --dry-run or --apply")
        sys.exit(1)

    db = SessionLocal()
    try:
        store = (
            db.query(models.MarketStore)
            .filter(models.MarketStore.name.ilike(f"%{args.store}%"))
            .order_by(models.MarketStore.id.asc())
            .first()
        )
        if not store:
            print(f"No store matching {args.store!r}")
            sys.exit(1)

        products = (
            db.query(models.Product)
            .filter(
                models.Product.store_id == store.id,
                or_(
                    models.Product.name.ilike("%netflix%"),
                    models.Product.name.ilike("%нетфлик%"),
                    models.Product.yandex_market_sku.ilike("NFLX%"),
                ),
            )
            .order_by(models.Product.id.asc())
            .all()
        )

        by_tier: dict[str, models.Product] = {}
        for p in products:
            if not in_netflix_subscription_group(p.name or "", p.description):
                continue
            tier = _tier_from_name(p.name or "")
            if tier in by_tier:
                print(f"WARN: duplicate tier {tier}: keep id={by_tier[tier].id}, skip id={p.id}")
                continue
            by_tier[tier] = p

        missing = [t for t in ("premium", "standard", "basic") if t not in by_tier]
        if missing:
            print("Missing tiers:", ", ".join(TIER_LABELS[t] for t in missing))
            for p in products:
                print(f"  id={p.id} tier={_tier_from_name(p.name or '')} price={p.selling_price} {p.name[:60]}")

        updates: list[tuple[models.Product, float, float]] = []
        for tier in ("premium", "standard", "basic"):
            p = by_tier.get(tier)
            if not p:
                continue
            old = float(p.selling_price or 0)
            new = round(old + args.delta, 2)
            updates.append((p, old, new))
            label = TIER_LABELS[tier]
            sku = p.yandex_market_sku or p.yandex_market_id or "?"
            print(f"{label}: id={p.id} sku={sku} {old:.0f} -> {new:.0f} RUB")

        if args.dry_run:
            print("Dry run — no changes.")
            return

        if not updates:
            print("Nothing to update.")
            sys.exit(1)

        bulk: list[dict] = []
        for p, _old, new in updates:
            sku = (p.yandex_market_sku or p.yandex_market_id or "").strip()
            if not sku:
                print(f"SKIP id={p.id}: no Yandex SKU")
                continue
            p.selling_price = new
            bulk.append({"sku": sku, "price": new})

        db.commit()

        api = YandexMarketAPI(business_id=updates[0][0].business_id, db=db, store_id=store.id)
        if bulk:
            api.update_bulk_prices(bulk)
            print(f"Pushed {len(bulk)} price(s) to Yandex.")
        print("Done.")
    finally:
        db.close()


if __name__ == "__main__":
    main()