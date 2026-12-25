"""Audit the digital product catalog for Yandex-upload completeness.

Checks each product.json for the fields needed so create_product() won't fail:
  - yandex_offer: shopSku, name, description, vendor, pictures, price, vat, type=DIGITAL
  - images (>=8), videos (>=1)
  - marketCategoryId / categoryId (leaf category)
  - parameterValues (publisher/developer + email delivery)
  - downloadable/model flags (or derivable)
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from paths import iter_product_json_files, PRODUCTS_DIR  # noqa: E402

EMAIL_DELIVERY_PARAM = 74564481


def main() -> int:
    files = sorted(iter_product_json_files())
    total = len(files)
    issues: Counter[str] = Counter()
    missing = {
        "shopSku": 0, "name": 0, "description": 0, "vendor": 0, "pictures": 0,
        "price": 0, "vat": 0, "type_not_digital": 0, "images_lt8": 0,
        "videos_lt1": 0, "category": 0, "email_delivery_param": 0,
        "downloadable_missing": 0, "model_missing": 0,
    }
    for pf in files:
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            issues["unreadable_json"] += 1
            continue
        yo = doc.get("yandex_offer") or {}
        if not isinstance(yo, dict):
            missing["shopSku"] += 1
            issues["no_yandex_offer"] += 1
            continue
        if not yo.get("shopSku"):
            missing["shopSku"] += 1
        if not yo.get("name"):
            missing["name"] += 1
        if not (yo.get("description") or "").strip():
            missing["description"] += 1
        if not yo.get("vendor"):
            missing["vendor"] += 1
        pics = yo.get("pictures") or []
        if len(pics) < 8:
            missing["pictures"] += 1
        pr = yo.get("price") or {}
        if not pr.get("value") and not pr.get("value") == 0:
            missing["price"] += 1
        if not yo.get("vat"):
            missing["vat"] += 1
        if (yo.get("type") or "").upper() != "DIGITAL":
            missing["type_not_digital"] += 1
        if len(doc.get("images") or []) < 8:
            missing["images_lt8"] += 1
        if len(doc.get("videos") or []) < 1:
            missing["videos_lt1"] += 1
        cat = (
            yo.get("marketCategoryId")
            or (doc.get("yandex_full_data") or {}).get("marketCategoryId")
            or doc.get("marketCategoryId")
            or doc.get("yandex_category_id")
        )
        if not cat:
            missing["category"] += 1
        pvs = yo.get("parameterValues") or (doc.get("yandex_full_data") or {}).get("parameterValues") or []
        if not any(p.get("parameterId") == EMAIL_DELIVERY_PARAM for p in pvs if isinstance(p, dict)):
            missing["email_delivery_param"] += 1
        yf = doc.get("yandex_full_data") or {}
        if not (yo.get("downloadable") or yf.get("downloadable")):
            missing["downloadable_missing"] += 1
        if not (yo.get("model") or yf.get("model")):
            missing["model_missing"] += 1

    print(f"catalog: total={total} products_dir={PRODUCTS_DIR}")
    print("--- missing counts ---")
    for k, v in missing.items():
        print(f"  {k}: {v}")
    print("--- other issues ---")
    for k, v in issues.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
