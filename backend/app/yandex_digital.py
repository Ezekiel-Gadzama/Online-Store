"""Helpers for Yandex Market digital order delivery (Partner API step-by-step/digital)."""
from __future__ import annotations

from typing import Any, Dict, Optional

# EMAIL / ACTIVATION_CODE → deliverDigitalGoods within 30 min after PROCESSING.
# STEAM_GIFT / CHAT → manual fulfillment, then PUT status DELIVERED.
_DELIVER_API_TYPES = frozenset({"EMAIL", "ACTIVATION_CODE"})
_MANUAL_DELIVERED_TYPES = frozenset({"STEAM_GIFT", "CHAT"})


def digital_delivery_meta(order_data: Optional[Dict[str, Any]]) -> Dict[str, Optional[str]]:
    """Extract delivery.type, delivery.digitalGoods.type, and steamLink from a Yandex order."""
    if not order_data or not isinstance(order_data, dict):
        return {
            "delivery_type": None,
            "digital_goods_type": None,
            "steam_link": None,
        }

    delivery = order_data.get("delivery") or {}
    delivery_type = delivery.get("type") if isinstance(delivery, dict) else None

    digital_goods_type = None
    steam_link = None
    if delivery_type == "DIGITAL" and isinstance(delivery, dict):
        dg = delivery.get("digitalGoods") or delivery.get("digital_goods") or {}
        if isinstance(dg, dict):
            digital_goods_type = (dg.get("type") or "EMAIL").upper()
            steam_link = dg.get("steamLink") or dg.get("steam_link")
        else:
            digital_goods_type = "EMAIL"

    return {
        "delivery_type": delivery_type,
        "digital_goods_type": digital_goods_type,
        "steam_link": steam_link,
    }


def uses_deliver_digital_goods(digital_goods_type: Optional[str]) -> bool:
    if not digital_goods_type:
        return True
    return digital_goods_type.upper() in _DELIVER_API_TYPES


def requires_manual_delivered_status(digital_goods_type: Optional[str]) -> bool:
    if not digital_goods_type:
        return False
    return digital_goods_type.upper() in _MANUAL_DELIVERED_TYPES