from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

# One env file for the repo. Docker Compose and scripts read this from the project root.
# The backend often starts with cwd=backend/, so the path is absolute and not cwd-relative.
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ROOT_ENV),
        case_sensitive=True,
        extra="ignore",  # Allow extra env vars (e.g. POSTGRES_USER, POSTGRES_PASSWORD) from .env
    )

    # Database
    DATABASE_URL: str = "postgresql://yandex_user:yandex_password@postgres:5432/yandex_market"
    
    # Note: Yandex Market API and SMTP settings are now configured per business in the Settings page
    # Each business must configure their own Yandex API credentials and SMTP settings
    
    # Security
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1200  # 20 hours
    
    # Frontend URL
    FRONTEND_URL: str = "http://localhost:3000"
    
    # Public URL for media files (used when uploading to Yandex)
    PUBLIC_URL: str = "http://localhost:8000"

    # Supply auto-buy (values live in .env only — never commit secrets)
    FULFILLMENT_GMAIL_ADDRESS: str = ""
    FULFILLMENT_GMAIL_APP_PASSWORD: str = ""
    FULFILLMENT_GMAIL_IMAP_HOST: str = "imap.gmail.com"
    FULFILLMENT_FALLBACK_GMAIL_ADDRESS: str = ""
    FULFILLMENT_FALLBACK_GMAIL_APP_PASSWORD: str = ""
    FULFILLMENT_ALERT_EMAIL: str = ""
    FULFILLMENT_CARD_PAN: str = ""
    FULFILLMENT_CARD_EXP: str = ""
    FULFILLMENT_CARD_CVC: str = ""
    FULFILLMENT_CARD_NAME: str = ""
    FULFILLMENT_BILLING_NAME: str = ""
    FULFILLMENT_BILLING_ORGANIZATION: str = ""
    FULFILLMENT_BILLING_ADDRESS_1: str = ""
    FULFILLMENT_BILLING_ADDRESS_2: str = ""
    FULFILLMENT_BILLING_SUBURB: str = ""
    FULFILLMENT_BILLING_CITY: str = ""
    FULFILLMENT_BILLING_STATE: str = ""
    FULFILLMENT_BILLING_POSTAL_CODE: str = ""
    FULFILLMENT_BILLING_COUNTRY: str = ""
    FULFILLMENT_BILLING_PHONE: str = ""
    FULFILLMENT_BILLING_EMAIL: str = ""
    # Eneba checkout: card (default) or opay. Use "auto" to pick OPay when configured and shown.
    FULFILLMENT_PAYMENT_METHOD: str = ""
    FULFILLMENT_OPAY_PHONE: str = ""
    FULFILLMENT_OPAY_PASSWORD: str = ""
    FULFILLMENT_OPAY_NIN: str = ""
    FULFILLMENT_OPAY_FIRST_NAME: str = ""
    FULFILLMENT_OPAY_LAST_NAME: str = ""
    SUPPLY_LOGIN_EMAIL: str = ""
    SUPPLY_LOGIN_PASSWORD: str = ""
    SUPPLY_LOGIN_MMOGA_PASSWORD: str = ""
    SUPPLY_LOGIN_STEAM_USERNAME: str = ""
    SUPPLY_LOGIN_STEAM_PASSWORD: str = ""
    CHROME_PROXY: str = "http://127.0.0.1:8118"
    SUPPLY_EMAIL_WAIT_MINUTES: int = 30
    SUPPLY_LOG_PATH: str = "logs/supply_fulfillment.log"


settings = Settings()


def get_frontend_url() -> str:
    """Public admin UI base URL for links in email (staff invite, password reset)."""
    raw = (settings.FRONTEND_URL or "").strip().rstrip("/")
    if raw and "localhost" not in raw and "127.0.0.1" not in raw:
        return raw
    pub = (settings.PUBLIC_URL or "").strip().rstrip("/")
    if pub and "localhost" not in pub and "127.0.0.1" not in pub:
        if pub.endswith(":8010"):
            return f"{pub[:-5]}:3010"
        return pub
    return raw or "http://localhost:3000"
