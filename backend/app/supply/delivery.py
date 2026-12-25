"""Deliver a parsed key back to the marketplace the order came from."""
from __future__ import annotations

from datetime import datetime

from app import models
from app.activation_dates import yandex_activate_till_date
from app.supply.templates_lib import fill_activation_template


class MarketplaceDeliveryAdapter:
    marketplace = "generic"

    def deliver(self, db, order: models.Order, product: models.Product, codes: list[str], extras: list[str]) -> dict:
        raise NotImplementedError


class YandexDeliveryAdapter(MarketplaceDeliveryAdapter):
    marketplace = "yandex"

    def deliver(self, db, order: models.Order, product: models.Product, codes: list[str], extras: list[str]) -> dict:
        from app.services.order_service import OrderService

        if not product.email_template_id:
            return {"success": False, "message": "product has no activation template"}
        email_template = (
            db.query(models.EmailTemplate)
            .filter(models.EmailTemplate.id == product.email_template_id)
            .first()
        )
        if not email_template or not (email_template.body or "").strip():
            return {"success": False, "message": "product has no activation template"}
        real_codes = [str(c).strip() for c in (codes or []) if c and str(c).strip()]
        # random_key is the only auto-generate switch, and it does not run on this path.
        # A template with the checkbox off is structure until the supplier email has a key.
        if not real_codes:
            return {"success": False, "message": "supplier email has no key; empty template was not sent"}
        filled, err = fill_activation_template(email_template.body, real_codes, extras)
        if err or not filled:
            return {"success": False, "message": err or "activation template could not be filled"}
        slip = _slip_html(filled)
        till = yandex_activate_till_date(email_template.activate_till_days)
        order_data = order.yandex_order_data or {}
        if isinstance(order_data, dict) and "order" in order_data:
            order_data = order_data["order"]
        items = (order_data or {}).get("items") or []
        item_id = None
        for item in items:
            offer = str(item.get("offerId") or item.get("shopSku") or "")
            if offer and offer in (product.yandex_market_id or "", product.yandex_market_sku or ""):
                item_id = item.get("id")
                break
        if item_id is None and len(items) == 1:
            item_id = items[0].get("id")
        if item_id is None:
            return {"success": False, "message": "missing yandex item id"}

        snapshot = {
            "codes": codes,
            "slip": slip,
            "activate_till": till,
            "yandex_item_id": item_id,
            "marketplace": "yandex",
        }
        svc = OrderService(db, business_id=order.business_id)
        svc.yandex_api.deliver_digital_goods(
            order.yandex_order_id,
            [{"id": item_id, "codes": codes, "slip": slip, "activate_till": till}],
        )
        order.marketplace_delivery_snapshot = snapshot
        order.activation_code_sent = True
        order.activation_code_sent_at = datetime.utcnow()
        order.status = models.OrderStatus.COMPLETED
        order.completed_at = datetime.utcnow()
        db.commit()
        return {"success": True, "snapshot": snapshot}


class OzonDeliveryAdapter(MarketplaceDeliveryAdapter):
    marketplace = "ozon"

    def deliver(self, db, order, product, codes, extras) -> dict:
        return {"success": False, "message": "ozon digital delivery is not wired yet"}


class WildberriesDeliveryAdapter(MarketplaceDeliveryAdapter):
    marketplace = "wildberries"

    def deliver(self, db, order, product, codes, extras) -> dict:
        return {"success": False, "message": "wildberries digital delivery is not wired yet"}


def _slip_html(text: str) -> str:
    if "<" in text and ">" in text:
        return text
    paragraphs: list[str] = []
    buf: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if buf:
                paragraphs.append("<p>" + "<br>".join(buf) + "</p>")
                buf = []
            continue
        buf.append(stripped)
    if buf:
        paragraphs.append("<p>" + "<br>".join(buf) + "</p>")
    return "".join(paragraphs) or text


def adapter_for(marketplace: str | None) -> MarketplaceDeliveryAdapter:
    key = (marketplace or "yandex").lower()
    if key == "ozon":
        return OzonDeliveryAdapter()
    if key in ("wildberries", "wb"):
        return WildberriesDeliveryAdapter()
    return YandexDeliveryAdapter()
