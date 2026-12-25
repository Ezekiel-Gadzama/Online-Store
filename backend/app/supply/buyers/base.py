"""Shared checkout contract. Shop classes override selectors and login."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PurchaseResult:
    status: str  # paid | needs_3ds | failed | out_of_stock
    supplier_order_ref: str | None = None
    detail: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class BaseShopBuyer:
    store_id: str = "generic"
    login_required: bool = False
    buy_button_texts: tuple[str, ...] = ("Buy now", "Add to cart", "Purchase", "Купить")
    cart_url: str | None = None

    def credentials(self) -> tuple[str, str]:
        from app.config import settings

        email = settings.SUPPLY_LOGIN_EMAIL or ""
        password = settings.SUPPLY_LOGIN_PASSWORD or ""
        if self.store_id == "mmoga" and settings.SUPPLY_LOGIN_MMOGA_PASSWORD:
            password = settings.SUPPLY_LOGIN_MMOGA_PASSWORD
        if self.store_id in ("steam", "ggdeals", "gameflip", "rockstar"):
            if settings.SUPPLY_LOGIN_STEAM_USERNAME:
                email = settings.SUPPLY_LOGIN_STEAM_USERNAME
            if settings.SUPPLY_LOGIN_STEAM_PASSWORD:
                password = settings.SUPPLY_LOGIN_STEAM_PASSWORD
        return email, password

    def purchase(
        self,
        url: str,
        quantity: int = 1,
        *,
        purchasable_amount: dict | None = None,
        selling_price_rub: float | None = None,
        offer_id: str | None = None,
    ) -> PurchaseResult:
        from app.supply.buyers.playwright_flow import run_checkout

        return run_checkout(
            self,
            url,
            quantity,
            purchasable_amount=purchasable_amount,
            selling_price_rub=selling_price_rub,
            offer_id=offer_id,
        )
