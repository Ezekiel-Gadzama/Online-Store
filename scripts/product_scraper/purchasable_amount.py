"""Variable-amount listings (gift cards, top-ups): one product.json, many purchasable values.

Stores like Startselect / OffGamers use one PDP URL with either preset tiles or a
free-form amount field. Catalog rows keep ``purchasable_amount`` on the JSON;
supply checkout reads ``supply_choice`` (minimum or order-matched amount).
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

_AMOUNT_NUM = re.compile(r"^([\d][\d.,]*)\s*(.*)$", re.I)
_MONEY_IN_TEXT = re.compile(
    r"(?:£|gbp)\s*([\d.,]+)|([\d.,]+)\s*(?:£|gbp)|"
    r"(?:€|eur)\s*([\d.,]+)|([\d.,]+)\s*(?:€|eur)|"
    r"(?:\$|usd)\s*([\d.,]+)|([\d.,]+)\s*(?:\$|usd)|"
    r"(?:R\$|brl)\s*([\d.,]+)|([\d.,]+)\s*(?:R\$|brl)",
    re.I,
)


def _float_amount(raw: str | float | int | None) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def normalize_currency(cur: str | None) -> str:
    c = (cur or "").strip().upper()
    if c in ("£", "POUND", "POUNDS"):
        return "GBP"
    if c in ("$", "DOLLAR", "DOLLARS"):
        return "USD"
    if c in ("€",):
        return "EUR"
    if c in ("R$",):
        return "BRL"
    return c or "EUR"


def build_purchasable_amount(
    *,
    kind: str = "preset_or_input",
    currency: str = "GBP",
    min_amount: float | None = None,
    max_amount: float | None = None,
    step: float | None = None,
    presets: list[float] | None = None,
    supply_choice: dict[str, Any] | None = None,
    detected_from_page: bool = False,
) -> dict[str, Any]:
    """Canonical ``purchasable_amount`` object for product.json and supply offers."""
    cur = normalize_currency(currency)
    preset_vals = sorted({_float_amount(x) for x in (presets or []) if _float_amount(x) is not None})
    out: dict[str, Any] = {
        "kind": kind,
        "currency": cur,
        "presets": preset_vals,
        "supply_choice": supply_choice or {},
    }
    if min_amount is not None:
        out["min"] = _float_amount(min_amount)
    if max_amount is not None:
        out["max"] = _float_amount(max_amount)
    if step is not None:
        out["step"] = _float_amount(step)
    if detected_from_page:
        out["detected_from_page"] = True
    if supply_choice and not supply_choice.get("currency"):
        supply_choice["currency"] = cur
    return out


def merge_supply_choice(doc: dict[str, Any], choice: dict[str, Any] | None) -> None:
    if not choice:
        return
    pa = doc.get("purchasable_amount")
    if not isinstance(pa, dict):
        pa = build_purchasable_amount(currency=choice.get("currency") or "EUR")
        doc["purchasable_amount"] = pa
    sc = dict(pa.get("supply_choice") or {})
    sc.update({k: v for k, v in choice.items() if v is not None})
    pa["supply_choice"] = sc
    if choice.get("amount") is not None:
        amt = _float_amount(choice["amount"])
        cur = normalize_currency(choice.get("currency") or pa.get("currency"))
        doc.setdefault("harvest_variants", {})
        if isinstance(doc["harvest_variants"], dict) and amt is not None:
            doc["harvest_variants"]["denomination"] = f"{cur.lower()}{amt:g}"


def yandex_group_block(group_key: str, doc: dict[str, Any]) -> dict[str, Any]:
    """Human-readable variant list for same Yandex card group (one URL, many amounts)."""
    pa = doc.get("purchasable_amount") if isinstance(doc.get("purchasable_amount"), dict) else {}
    presets = pa.get("presets") or []
    cur = pa.get("currency") or "EUR"
    listed = []
    base_sku = (doc.get("yandex_offer") or {}).get("shopSku") or group_key
    for amt in presets:
        listed.append(
            {
                "amount": amt,
                "currency": cur,
                "denomination_label": f"{amt:g} {cur}",
                "shopSku_hint": f"{base_sku}-{cur.lower()}{amt:g}",
            }
        )
    return {
        "group_key": group_key,
        "same_listing_url": True,
        "listed_amount_options": listed,
        "note": "Publish one Yandex offer per amount in the group; supply bot uses supply_choice.",
    }


def detect_from_html(html: str, url: str = "") -> dict[str, Any] | None:
    """Best-effort parse of preset amounts / min-max from listing HTML."""
    if not html or len(html) < 200:
        return None
    low = html.lower()
    currency = "EUR"
    if "£" in html or "gbp" in low or "/gb-" in low or "/gb/" in low:
        currency = "GBP"
    elif "brl" in low or "r$" in html:
        currency = "BRL"
    elif "$" in html and "usd" in low:
        currency = "USD"

    presets: set[float] = set()
    for m in re.finditer(r"(?:£|€|\$|R\$)\s*([\d][\d.,]*)", html):
        v = _float_amount(m.group(1))
        if v is not None and 0 < v < 100_000:
            presets.add(v)
    for m in re.finditer(r'value=["\']([\d.]+)["\']', html):
        v = _float_amount(m.group(1))
        if v is not None and 1 <= v <= 100_000:
            presets.add(v)

    min_a = max_a = None
    mm = re.search(r"min(?:imum)?[^0-9]{0,20}([\d.,]+)", low)
    if mm:
        min_a = _float_amount(mm.group(1))
    mx = re.search(r"max(?:imum)?[^0-9]{0,20}([\d.,]+)", low)
    if mx:
        max_a = _float_amount(mx.group(1))

    if not presets and min_a is None and max_a is None:
        if "variable" in low or "custom amount" in low or "enter amount" in low:
            return build_purchasable_amount(
                kind="preset_or_input",
                currency=currency,
                min_amount=min_a,
                max_amount=max_a,
                detected_from_page=True,
            )
        return None

    kind = "preset_list"
    if min_a is not None or max_a is not None or "variable" in urlparse(url).path.lower():
        kind = "preset_or_input"

    return build_purchasable_amount(
        kind=kind,
        currency=currency,
        min_amount=min_a,
        max_amount=max_a,
        presets=sorted(presets) if presets else None,
        detected_from_page=True,
    )


def purchasable_amount_for_supply(doc: dict[str, Any]) -> dict[str, Any] | None:
    pa = doc.get("purchasable_amount")
    if isinstance(pa, dict) and pa.get("supply_choice"):
        return pa
    return None


def attach_to_purchase_link(link: dict[str, Any], doc: dict[str, Any]) -> None:
    pa = purchasable_amount_for_supply(doc)
    if pa:
        link["purchasable_amount"] = json.loads(json.dumps(pa))