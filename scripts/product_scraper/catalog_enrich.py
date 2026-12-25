"""Apply region_signals, preorder, and unique_key v2 to product.json payloads."""
from __future__ import annotations

import re
from typing import Any

from region_extract import (
    activation_country_for_key,
    collect_text_from_doc,
    extract_region_signals,
    regions_from_doc,
)

_PREORDER_LABEL = re.compile(r"\bpre[- ]?order\b", re.I)
_RELEASE_DATE = re.compile(
    r"(?:release(?:s)?|available(?:\s+on)?|launches?)\s*(?:on|date)?\s*[:.]?\s*"
    r"(\d{1,2}[./\-]\d{1,2}[./\-]\d{2,4}|\d{4}-\d{2}-\d{2}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})",
    re.I,
)
_EARLY_ACCESS = re.compile(
    r"(\d+)\s*days?\s*(?:of\s+)?(?:advanced|early)\s*access",
    re.I,
)
_STATUS_PREORDER = re.compile(r"\bPRE[- ]?ORDER\b", re.I)


def parse_preorder_from_text(
    name: str | None,
    description: str | None,
    *,
    release_date_field: str | None = None,
    extra_labels: list[str] | None = None,
) -> dict[str, Any] | None:
    blob = f"{name or ''}\n{description or ''}"
    labels = extra_labels or []
    is_po = bool(_PREORDER_LABEL.search(blob)) or any(_STATUS_PREORDER.search(x) for x in labels)
    if release_date_field and not is_po:
        return None
    if not is_po and not release_date_field:
        return None
    rel = release_date_field
    m = _RELEASE_DATE.search(blob)
    if m and not rel:
        rel = m.group(1).strip()
    early_note = None
    em = _EARLY_ACCESS.search(blob)
    if em:
        early_note = f"{em.group(1)} days advanced access"
    platform_delivery = None
    low = (name or "").lower()
    for kw in ("steam", "xbox", "playstation", "ps5", "ps4", "epic", "ubisoft", "origin", "gog"):
        if kw in low:
            platform_delivery = kw.upper() if kw in ("ps5", "ps4") else kw.title()
            break
    return {
        "release_date": rel,
        "early_access_date": None,
        "early_access_note": early_note,
        "platform_delivery": platform_delivery,
        "source_status_label": "PRE-ORDER" if is_po else None,
        "buyer_notes": (
            "Digital pre-order: key or entitlement is typically delivered on or after the "
            "release date per the seller's policy."
            if is_po
            else None
        ),
    }


def enrich_product_dict(
    doc: dict,
    *,
    extra_description: str | None = None,
    skip_rich_listing: bool = False,
) -> dict:
    """Mutates and returns doc with region_signals, activation_country, preorder, unique_key."""
    harvest_url_region = doc.get("harvest_region")
    if not harvest_url_region and doc.get("source_url"):
        from harvest_region import derive_harvest_region, site_id_from_store

        harvest_url_region = derive_harvest_region(
            url=str(doc["source_url"]),
            site_id=doc.get("harvest_site_id"),
            store_label=doc.get("catalog_source") or doc.get("source_store"),
        )
        if harvest_url_region:
            doc["harvest_region"] = harvest_url_region

    name, desc, reviews, seller = collect_text_from_doc(doc)
    narrative = (doc.get("listing_body") or "").strip()
    if extra_description:
        desc = f"{desc}\n{extra_description}"
    signals = extract_region_signals(
        name=name,
        description=desc,
        reviews=reviews,
        seller_text=seller,
        narrative=narrative if len(narrative) > 200 else None,
    )
    doc["region_signals"] = signals
    if harvest_url_region and isinstance(signals, dict):
        signals.setdefault("harvest_storefront", harvest_url_region)
    seed_region = doc.get("region") or "Global"
    if seed_region == "Global" and harvest_url_region:
        seed_region = harvest_url_region
    ac = activation_country_for_key(signals, seed_region)
    from catalog_identity import explicit_global_in_name

    if harvest_url_region and (not ac or str(ac).lower() in ("global", "worldwide")):
        if not explicit_global_in_name(name):
            ac = harvest_url_region
    doc["activation_country"] = ac
    primary, countries = regions_from_doc(doc)
    doc["region"] = primary
    if countries:
        doc["regions"] = countries

    po = parse_preorder_from_text(
        name,
        desc,
        release_date_field=doc.get("release_date"),
        extra_labels=[doc.get("type_label") or ""],
    )
    if po:
        doc["is_preorder"] = True
        doc["preorder"] = po
    else:
        doc["is_preorder"] = bool(doc.get("is_preorder"))
        if not doc["is_preorder"]:
            doc.pop("preorder", None)

    from catalog_identity import apply_identity_to_doc

    apply_identity_to_doc(doc)
    if not skip_rich_listing:
        from yandex_buyer_text import apply_rich_listing_text

        apply_rich_listing_text(doc)
    return doc