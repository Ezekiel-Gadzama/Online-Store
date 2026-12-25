"""Patch every digital product.json so Yandex upload won't fail.

Adds/repairs, per product:
  - marketCategoryId (inferred leaf category via yandex_catalog_rules)
  - downloadable=true + model=DBS (digital offer flags)
  - email-delivery characteristic (74564481=74564487)
  - publisher/developer characteristics for video-game cards
  - vendor fallback (brand/game/name)

Run: python scripts/product_scraper/finalize_digital_products.py [--apply] [--limit N]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from paths import iter_product_json_files  # noqa: E402
from app.services.yandex_catalog_rules import (  # noqa: E402
    CATEGORY_VIDEO_GAMES,
    DEVELOPER_PARAM_ID,
    DIGITAL_DELIVERY_EMAIL_VALUE_ID,
    DIGITAL_DELIVERY_PARAM_ID,
    PUBLISHER_RU_PARAM_ID,
    infer_digital_category,
)


def _infer_publisher(doc: dict) -> str:
    for k in ("brand", "publisher", "vendor", "game", "series", "name"):
        v = doc.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return doc.get("name") or "Digital"


def finalize(doc: dict) -> dict[str, int]:
    out = {"category": 0, "email_param": 0, "digital_flag": 0, "vendor": 0}
    yo = doc.get("yandex_offer")
    if not isinstance(yo, dict):
        yo = {}
        doc["yandex_offer"] = yo
    yf = doc.get("yandex_full_data")
    if not isinstance(yf, dict):
        yf = {}
        doc["yandex_full_data"] = yf

    # 1. Leaf category.
    cat = yo.get("marketCategoryId") or yf.get("marketCategoryId") or doc.get("marketCategoryId")
    if not cat:
        cat = infer_digital_category(doc.get("name"), doc.get("source_url", ""), doc.get("catalog_source", ""))
        yo["marketCategoryId"] = cat
        yf["marketCategoryId"] = cat
        out["category"] = 1

    # 2. Digital offer flags.
    if not yo.get("downloadable") or not yo.get("model"):
        yo["downloadable"] = True
        yo["model"] = "DBS"
        yf["downloadable"] = True
        yf["model"] = "DBS"
        out["digital_flag"] = 1

    # 3. Vendor.
    if not yo.get("vendor"):
        yo["vendor"] = _infer_publisher(doc)
        out["vendor"] = 1

    # 4. parameterValues: email delivery (+ publisher/developer for games).
    pvs = [dict(p) for p in (yo.get("parameterValues") or yf.get("parameterValues") or []) if isinstance(p, dict)]
    has_email = any(p.get("parameterId") == DIGITAL_DELIVERY_PARAM_ID for p in pvs)
    if not has_email:
        pvs.append({"parameterId": DIGITAL_DELIVERY_PARAM_ID, "valueId": DIGITAL_DELIVERY_EMAIL_VALUE_ID})
        out["email_param"] = 1
    if cat == CATEGORY_VIDEO_GAMES:
        has_dev = any(p.get("parameterId") == DEVELOPER_PARAM_ID for p in pvs)
        has_pub = any(p.get("parameterId") == PUBLISHER_RU_PARAM_ID for p in pvs)
        pub = _infer_publisher(doc)
        if not has_dev:
            pvs.append({"parameterId": DEVELOPER_PARAM_ID, "value": pub})
        if not has_pub:
            pvs.append({"parameterId": PUBLISHER_RU_PARAM_ID, "value": pub})
    yo["parameterValues"] = pvs
    yf["parameterValues"] = pvs
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    files = sorted(iter_product_json_files())
    if args.limit:
        files = files[: args.limit]
    changed = total = 0
    stats = {"category": 0, "email_param": 0, "digital_flag": 0, "vendor": 0}
    for pf in files:
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        total += 1
        r = finalize(doc)
        if any(r.values()):
            changed += 1
            for k, v in r.items():
                stats[k] += v
            if args.apply:
                pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"finalize: total={total} changed={changed} apply={args.apply} stats={stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
