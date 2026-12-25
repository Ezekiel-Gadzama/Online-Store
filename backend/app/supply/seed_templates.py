"""Seed activation templates + product->template mappings from the tracked JSON.

Run: python backend/app/supply/seed_templates.py
Reads: scripts/product_scraper/config/activation_templates.json
Idempotent: upserts templates by name, assigns product.email_template_id by SKU.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))

from app.database import SessionLocal  # noqa: E402
from app import models  # noqa: E402

JSON_PATH = (
    Path(__file__).resolve().parents[3]
    / "scripts"
    / "product_scraper"
    / "config"
    / "activation_templates.json"
)


def main() -> int:
    if not JSON_PATH.is_file():
        print(f"missing {JSON_PATH}")
        return 2
    payload = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    templates = payload.get("templates") or []
    product_map = payload.get("product_template_map") or {}

    db = SessionLocal()
    try:
        key_by_template_id: dict[str, int] = {}
        for spec in templates:
            name = spec.get("name") or ""
            if not name:
                continue
            existing = db.query(models.EmailTemplate).filter(models.EmailTemplate.name == name).first()
            if existing:
                existing.body = spec.get("body") or existing.body
                existing.random_key = bool(spec.get("random_key", False))
                existing.required_login = bool(spec.get("required_login", False))
                existing.activate_till_days = int(spec.get("activate_till_days", 30))
                db.commit()
                key_by_template_id[spec.get("key")] = existing.id
                continue
            tpl = models.EmailTemplate(
                business_id=int(spec.get("business_id") or 2),
                store_id=int(spec.get("store_id")) if spec.get("store_id") else None,
                name=name,
                body=spec.get("body") or "",
                random_key=bool(spec.get("random_key", False)),
                required_login=bool(spec.get("required_login", False)),
                activate_till_days=int(spec.get("activate_till_days", 30)),
            )
            db.add(tpl)
            db.flush()
            key_by_template_id[spec.get("key")] = tpl.id
        db.commit()

        assigned = 0
        for sku, key in product_map.items():
            tid = key_by_template_id.get(key)
            if not tid:
                continue
            prod = (
                db.query(models.Product)
                .filter(
                    (models.Product.yandex_market_sku == sku)
                    | (models.Product.yandex_market_id == sku)
                )
                .first()
            )
            if prod and prod.email_template_id != tid:
                prod.email_template_id = tid
                assigned += 1
        db.commit()
        print(f"seeded {len(templates)} templates, assigned {assigned} products")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
