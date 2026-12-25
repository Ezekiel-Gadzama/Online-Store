"""Export activation templates from the DB to a tracked JSON file (portable across servers).

Run: python scripts/product_scraper/export_activation_templates.py
Writes: scripts/product_scraper/config/activation_templates.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))

from app.database import SessionLocal  # noqa: E402
from app import models  # noqa: E402

OUT = Path(__file__).resolve().parent / "config" / "activation_templates.json"


def main() -> int:
    db = SessionLocal()
    try:
        rows = db.query(models.EmailTemplate).order_by(models.EmailTemplate.id.asc()).all()
        payload = {
            "_comment": "Activation templates seeded from email_templates. product key is matched by stable `key`.",
            "templates": [
                {
                    "key": t.name.strip().lower().replace(" ", "_").replace("—", "-"),
                    "name": t.name,
                    "body": t.body or "",
                    "random_key": bool(t.random_key),
                    "required_login": bool(t.required_login),
                    "activate_till_days": int(t.activate_till_days or 30),
                    "business_id": int(t.business_id),
                    "store_id": int(t.store_id) if t.store_id else None,
                }
                for t in rows
            ],
            "product_template_map": {},
        }
        # Map products -> template key (by yandex_market_sku).
        prods = (
            db.query(models.Product)
            .filter(models.Product.email_template_id.isnot(None))
            .all()
        )
        key_by_id = {t.id: t.name.strip().lower().replace(" ", "_").replace("—", "-") for t in rows}
        for p in prods:
            sku = p.yandex_market_sku or p.yandex_market_id
            if sku and p.email_template_id in key_by_id:
                payload["product_template_map"][sku] = key_by_id[p.email_template_id]
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"exported {len(rows)} templates + {len(payload['product_template_map'])} product mappings -> {OUT}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
