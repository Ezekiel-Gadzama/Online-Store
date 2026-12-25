"""Apply VPS / docker .env Yandex and SMTP values to app_settings."""
import os
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app import models


def _env(key: str) -> str:
    return (os.environ.get(key) or "").strip()


def _yandex_credential_payload(
    token: str,
    yandex_business: str,
    campaign: str,
) -> Dict[str, str]:
    creds: Dict[str, str] = {
        "business_id": yandex_business,
        "api_url": "https://api.partner.market.yandex.ru",
    }
    if token:
        creds["api_token"] = token
    if campaign:
        creds["campaign_id"] = campaign
    return creds


def _apply_yandex_fields(
    settings_row: models.AppSettings,
    token: str,
    yandex_business: str,
    campaign: str,
) -> None:
    if token:
        settings_row.yandex_api_token = token
    settings_row.yandex_business_id = yandex_business
    if campaign:
        settings_row.yandex_campaign_id = campaign
    settings_row.yandex_api_url = "https://api.partner.market.yandex.ru"


def _apply_smtp_fields(settings_row: models.AppSettings) -> None:
    smtp_user = _env("SMTP_USER")
    smtp_password = _env("SMTP_PASSWORD")
    if not (smtp_user and smtp_password):
        return
    settings_row.smtp_host = _env("SMTP_HOST") or "smtp.gmail.com"
    settings_row.smtp_port = int(_env("SMTP_PORT") or "587")
    settings_row.smtp_user = smtp_user
    settings_row.smtp_password = smtp_password
    settings_row.smtp_from_email = _env("SMTP_FROM_EMAIL") or smtp_user


def push_yandex_env_to_store_connections(
    db: Session,
    business_id: int,
    token: str,
    yandex_business: str,
    campaign: str,
) -> int:
    """Keep per-store marketplace connections aligned with server .env (fixes stale tokens)."""
    if not token:
        return 0
    creds_patch = _yandex_credential_payload(token, yandex_business, campaign)
    store_ids = [
        row[0]
        for row in db.query(models.MarketStore.id)
        .filter(models.MarketStore.owner_id == business_id)
        .all()
    ]
    updated = 0
    for store_id in store_ids:
        conns = (
            db.query(models.StoreMarketplaceConnection)
            .filter(
                models.StoreMarketplaceConnection.store_id == store_id,
                models.StoreMarketplaceConnection.marketplace == "yandex",
            )
            .all()
        )
        for conn in conns:
            merged: Dict[str, Any] = dict(conn.credentials or {})
            merged.update(creds_patch)
            conn.credentials = merged
            updated += 1
        if conns:
            from app.marketplace_service import sync_yandex_app_settings

            sync_yandex_app_settings(db, store_id)
    return updated


def apply_env_settings_for_business(db: Session, business_id: int) -> None:
    token = _env("YANDEX_MARKET_API_TOKEN")
    yandex_business = _env("YANDEX_MARKET_BUSINESS_ID") or "217104046"
    campaign = _env("YANDEX_MARKET_CAMPAIGN_ID")

    if token and not campaign:
        try:
            from app.yandex_campaigns import fetch_campaigns_list

            camps = fetch_campaigns_list(
                token,
                business_id=yandex_business or None,
            )
            if camps:
                campaign = str(camps[0].get("id", ""))
        except Exception:
            pass

    settings_rows = (
        db.query(models.AppSettings)
        .filter(models.AppSettings.business_id == business_id)
        .order_by(models.AppSettings.id.asc())
        .all()
    )
    if not settings_rows:
        settings_rows = [models.AppSettings(business_id=business_id)]
        db.add(settings_rows[0])

    for settings_row in settings_rows:
        _apply_yandex_fields(settings_row, token, yandex_business, campaign)
        _apply_smtp_fields(settings_row)

    push_yandex_env_to_store_connections(db, business_id, token, yandex_business, campaign)

    db.commit()


def apply_env_yandex_for_all_admins(db: Session) -> int:
    """Sync YANDEX_MARKET_* from environment for every admin account (VPS startup / bootstrap)."""
    if not _env("YANDEX_MARKET_API_TOKEN"):
        return 0
    admins = db.query(models.User).filter(models.User.is_admin.is_(True)).all()
    for admin in admins:
        apply_env_settings_for_business(db, admin.id)
    return len(admins)