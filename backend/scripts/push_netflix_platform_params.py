"""Set Yandex parameterValues Платформа (24915630): ПК, mobile, tablet, TV."""
from __future__ import annotations

import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.database import SessionLocal
from app import models
from app.services.yandex_api import YandexMarketAPI

PLATFORM_PARAM_ID = 24915630
PLATFORM_VALUE_IDS = {
    "pc": 39020444,
    "mobile": 39020439,
}

# Category enum has only ПК + мобильное устройство; tablet/TV via allowCustomValues.
PLATFORM_ENTRIES = [
    {"parameterId": PLATFORM_PARAM_ID, "valueId": PLATFORM_VALUE_IDS["pc"]},
    {"parameterId": PLATFORM_PARAM_ID, "valueId": PLATFORM_VALUE_IDS["mobile"]},
    {"parameterId": PLATFORM_PARAM_ID, "value": "планшет"},
    {"parameterId": PLATFORM_PARAM_ID, "value": "телевизор"},
]

SUBSCRIPTION_IDS = (22, 23, 24)


def merge_platform_parameter_values(existing: list) -> list:
    kept = [
        pv
        for pv in (existing or [])
        if not (isinstance(pv, dict) and pv.get("parameterId") == PLATFORM_PARAM_ID)
    ]
    return kept + PLATFORM_ENTRIES


db = SessionLocal()
try:
    store = (
        db.query(models.MarketStore)
        .filter(models.MarketStore.name.ilike("%easyplay%"))
        .first()
    )
    q = db.query(models.Product).filter(models.Product.id.in_(SUBSCRIPTION_IDS))
    if store:
        q = q.filter(models.Product.store_id == store.id)
    products = q.all()
    if not products:
        raise SystemExit("No Netflix subscription products found")

    for p in products:
        base = dict(p.yandex_full_data or {})
        old = base.get("parameterValues") or []
        new_pvals = merge_platform_parameter_values(old)
        base["parameterValues"] = new_pvals
        p.yandex_full_data = base
        p.yandex_platform = "ПК, мобильное устройство, планшет, телевизор"
        db.add(p)
        db.commit()

        api = YandexMarketAPI(business_id=p.business_id, db=db, store_id=p.store_id)
        api.update_product_parameter_values(p, new_pvals)
        print(f"OK id={p.id} sku={p.yandex_market_sku} platform params={len(PLATFORM_ENTRIES)}")
finally:
    db.close()