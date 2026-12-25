"""Push current DB name/description for Netflix subscription SKUs to Yandex."""
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.database import SessionLocal
from app import models
from app.services.yandex_api import YandexMarketAPI
from netflix_personal_copy import in_netflix_subscription_group

IDS = [22, 23, 24]

db = SessionLocal()
try:
    for pid in IDS:
        p = db.query(models.Product).filter(models.Product.id == pid).first()
        if not p:
            print(f"missing id={pid}")
            continue
        if not in_netflix_subscription_group(p.name or "", p.description):
            print(f"skip id={pid} not subscription")
            continue
        api = YandexMarketAPI(business_id=p.business_id, db=db, store_id=p.store_id)
        api.update_product_name_description(
            p, name=p.name or "", description=p.description or ""
        )
        print(f"OK id={pid} sku={p.yandex_market_sku}")
finally:
    db.close()