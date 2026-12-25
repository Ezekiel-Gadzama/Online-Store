"""Rank supplier offers cheapest-first."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse


STORE_HOSTS: dict[str, str] = {
    "eneba.com": "eneba",
    "startselect.com": "startselect",
    "cjs-cdkeys.com": "cdkeys",
    "cdkeys.com": "cdkeys",
    "instant-gaming.com": "instant_gaming",
    "mmoga.com": "mmoga",
    "seagm.com": "seagm",
    "offgamers.com": "offgamers",
    "hrkgame.com": "hrk",
    "difmark.com": "difmark",
    "play-asia.com": "playasia",
    "recharge.com": "recharge",
    "nuuvem.com": "nuuvem",
    "steampowered.com": "steam",
    "driffle.com": "driffle",
    "loaded.com": "loaded",
    "g2a.com": "g2a",
    "kinguin.net": "kinguin",
    "gamivo.com": "gamivo",
    "k4g.com": "k4g",
    "royalcdkeys.com": "royalcdkeys",
    "electronicfirst.com": "electronicfirst",
    "gg.deals": "ggdeals",
    "gameflip.com": "gameflip",
    "rockstargames.com": "rockstar",
}


def store_id_from_url(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    for suffix, sid in STORE_HOSTS.items():
        if host == suffix or host.endswith("." + suffix):
            return sid
    slug = re.sub(r"[^a-z0-9]+", "_", host.split(".")[0] if host else "unknown")
    return slug or "unknown"


@dataclass
class SupplyOffer:
    store: str
    url: str
    price_rub: float | None = None
    name: str | None = None
    purchasable_amount: dict[str, Any] | None = None
    offer_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        out = {
            "store": self.store,
            "url": self.url,
            "price_rub": self.price_rub,
            "name": self.name,
        }
        if self.offer_id:
            out["offer_id"] = self.offer_id
        if self.purchasable_amount:
            out["purchasable_amount"] = self.purchasable_amount
        return out


def offers_from_product(product) -> list[SupplyOffer]:
    raw = product.supply_offers or []
    out: list[SupplyOffer] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        url = (item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        price = item.get("price_rub")
        try:
            price_f = float(price) if price is not None else None
        except (TypeError, ValueError):
            price_f = None
        pa = item.get("purchasable_amount")
        if not isinstance(pa, dict):
            pa = None
        out.append(
            SupplyOffer(
                store=(item.get("store") or store_id_from_url(url)),
                url=url,
                price_rub=price_f,
                name=item.get("name"),
                purchasable_amount=pa,
                offer_id=item.get("offer_id"),
            )
        )
    if product.supplier_url and product.supplier_url not in seen:
        out.append(
            SupplyOffer(
                store=store_id_from_url(product.supplier_url),
                url=product.supplier_url,
                price_rub=float(product.cost_price or 0) or None,
                name=product.supplier_name,
            )
        )
    # Eneba-first: try every eneba offer (cheapest within eneba) before any
    # other store, even when a non-eneba offer is cheaper. Within each group,
    # sort by price (cheapest first, unknown last).
    out.sort(
        key=lambda o: (
            (o.store or "").lower() != "eneba",
            o.price_rub is None,
            o.price_rub or 10**12,
        )
    )
    return out
