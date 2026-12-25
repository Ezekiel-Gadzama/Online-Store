"""Re-apply Russian-only Netflix copy and push to Yandex (EasyPlay)."""
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.database import SessionLocal
from app import models
from app.services.yandex_api import YandexMarketAPI
from netflix_personal_copy import plan_update

db = SessionLocal()
try:
    store = (
        db.query(models.MarketStore)
        .filter(models.MarketStore.name.ilike("%easyplay%"))
        .first()
    )
    q = db.query(models.Product)
    if store:
        q = q.filter(models.Product.store_id == store.id)
    products = q.order_by(models.Product.id).all()
    for p in products:
        plan = plan_update(p.name or "", p.description)
        if not plan:
            continue
        new_name, new_desc = plan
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
        api = YandexMarketAPI(business_id=p.business_id, db=db, store_id=p.store_id)
        api.update_product_name_description(p, name=new_name, description=new_desc)
        print(f"OK id={p.id}: {new_name[:85]}...")
finally:
    db.close()