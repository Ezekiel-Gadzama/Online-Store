"""Apply YANDEX_MARKET_* from server .env to app_settings + store marketplace connections."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app import models
from app.vps_env import apply_env_yandex_for_all_admins
from app.services.yandex_api import YandexMarketAPI


def main() -> None:
    db = SessionLocal()
    try:
        n = apply_env_yandex_for_all_admins(db)
        print(f"Synced env Yandex credentials for {n} admin(s)")

        row = (
            db.query(models.AppSettings)
            .filter(
                models.AppSettings.store_id.isnot(None),
                models.AppSettings.yandex_api_token.isnot(None),
            )
            .order_by(models.AppSettings.id.asc())
            .first()
        )
        if not row:
            row = (
                db.query(models.AppSettings)
                .filter(models.AppSettings.yandex_api_token.isnot(None))
                .order_by(models.AppSettings.id.asc())
                .first()
            )
        if not row:
            print("FAIL: no yandex_api_token in app_settings after sync")
            sys.exit(1)

        api = YandexMarketAPI(
            business_id=row.business_id,
            db=db,
            store_id=row.store_id,
        )
        check = api.verify_api_access()
        status = check.get("status")
        print(f"verify_api_access: {status}")
        if status == "ERROR":
            print(check)
            sys.exit(2)
        body = {}
        if api.campaign_id and str(api.campaign_id).isdigit():
            body["campaignIds"] = [int(api.campaign_id)]
        orders = api._fetch_v1_business_orders(body, log_first_page=False)
        print(f"orders probe: OK ({len(orders)} orders)")
        sys.exit(0)
    finally:
        db.close()


if __name__ == "__main__":
    main()