"""Yandex shop article numbers (offerId / shopSku) in MRKT-XXXXXXXX form."""
from __future__ import annotations

import secrets
import string

_ALPHABET = string.ascii_uppercase + string.digits
_PREFIX = "MRKT-"


def generate_mrkt_offer_id() -> str:
    body = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    return f"{_PREFIX}{body}"


def is_mrkt_offer_id(value: str | None) -> bool:
    if not value or not isinstance(value, str):
        return False
    v = value.strip().upper()
    if not v.startswith(_PREFIX) or len(v) != len(_PREFIX) + 8:
        return False
    tail = v[len(_PREFIX) :]
    return all(c in _ALPHABET for c in tail)


def allocate_mrkt_offer_id(db, business_id: int) -> str:
    from app import models

    for _ in range(64):
        oid = generate_mrkt_offer_id()
        taken = (
            db.query(models.Product.id)
            .filter(
                models.Product.business_id == business_id,
                (
                    (models.Product.yandex_market_id == oid)
                    | (models.Product.yandex_market_sku == oid)
                ),
            )
            .first()
        )
        if not taken:
            return oid
    raise RuntimeError("Could not allocate unique MRKT offer id")