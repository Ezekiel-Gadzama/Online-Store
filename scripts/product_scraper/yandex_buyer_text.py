"""Rich buyer-facing text for Yandex Market (and listing_rich_text on product.json)."""
from __future__ import annotations

import re
from typing import Any

from catalog_fields import primary_listing

MAX_LEN = 6000

_BOILER_TAIL = re.compile(
    r"\n(?:Platform:|Region:|Works on:|Languages:|Publisher:|Release date:|"
    r"Type:|Source:|Listing:|Price at|Buy this exact listing)",
    re.I,
)


def _line(label: str, value: str | None) -> str | None:
    if not value:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    if not value:
        return None
    return f"{label}: {value}"


def _list_line(label: str, items: list | None) -> str | None:
    if not items:
        return None
    clean = [str(x).strip() for x in items if x]
    if not clean:
        return None
    return f"{label}: {', '.join(clean)}"


def narrative_from_doc(doc: dict) -> str:
    """Game/store narrative body, not structural boilerplate."""
    for key in ("listing_body", "source_description", "description"):
        val = doc.get(key)
        if isinstance(val, str) and len(val.strip()) > 40:
            return val.strip()
    yd = doc.get("yandex_offer") if isinstance(doc.get("yandex_offer"), dict) else {}
    old = (yd.get("description") or "").strip()
    if not old:
        return ""
    parts = _BOILER_TAIL.split(old, maxsplit=1)
    head = parts[0].strip()
    name = (doc.get("name") or "").strip()
    if head == name:
        return ""
    if head.startswith(name):
        rest = head[len(name) :].strip()
        return rest
    if len(head) > 80 and "Source:" not in head[:120]:
        return head
    return ""


def build_buyer_rich_text(doc: dict) -> str:
    """Plain-text listing suitable for Yandex ``description`` (≤6000 chars)."""
    name = (doc.get("name") or "").strip()
    lines: list[str] = []
    if name:
        lines.append(name)

    narrative = narrative_from_doc(doc)
    if narrative:
        lines.append("")
        lines.append(narrative)

    sig = doc.get("region_signals") if isinstance(doc.get("region_signals"), dict) else {}
    countries = sig.get("countries_mentioned") or doc.get("regions") or []
    phrases = sig.get("available_in_phrases") or []

    lines.append("")
    lines.append("——— Product details ———")

    edition = doc.get("edition")
    if edition and str(edition).lower() != "standard":
        lines.append(_line("Edition", edition) or "")

    plat_line = _line("Platform", doc.get("platform"))
    plats = doc.get("platforms")
    if plats and len(plats) > 1:
        plat_line = _line("Platforms", ", ".join(plats))
    for maybe in (
        plat_line,
        _line("DRM / launcher", doc.get("drm")),
        _line("Product type", doc.get("product_type")),
        _line("Fulfillment", doc.get("fulfillment")),
        _line("Catalog", doc.get("catalog_kind")),
    ):
        if maybe:
            lines.append(maybe)

    ac = doc.get("activation_country") or doc.get("region")
    lines.append(_line("Activation region", ac) or "Activation region: see below")
    if countries:
        lines.append(_list_line("Regions mentioned in listing", countries) or "")
    for ph in phrases[:4]:
        lines.append(f"• {ph}")

    if doc.get("account_type") == "shared":
        lines.append("")
        lines.append(
            "Account type: shared/offline account — not a personal Steam (or platform) "
            "key. Read seller terms before purchase."
        )

    po = doc.get("preorder") if isinstance(doc.get("preorder"), dict) else None
    if doc.get("is_preorder") or po:
        lines.append("")
        lines.append("——— Pre-order ———")
        lines.append("Status: Pre-order")
        if po:
            for label, key in (
                ("Release date", "release_date"),
                ("Early access", "early_access_date"),
                ("Early access note", "early_access_note"),
                ("Delivery", "platform_delivery"),
                ("Seller label", "source_status_label"),
            ):
                row = _line(label, po.get(key))
                if row:
                    lines.append(row)
            if po.get("buyer_notes"):
                lines.append(str(po["buyer_notes"]))
        elif doc.get("release_date"):
            lines.append(_line("Release date", doc["release_date"]) or "")

    spec_block = [
        _list_line("Works on", doc.get("works_on")),
        _list_line("Languages", doc.get("languages")),
        _list_line("Genres", doc.get("genres")),
        _line("Publisher", doc.get("publisher")),
        _line("Developer", doc.get("developer")),
        _line("Release date", doc.get("release_date")),
    ]
    spec_block = [x for x in spec_block if x]
    if spec_block:
        lines.append("")
        lines.append("——— Specifications ———")
        lines.extend(spec_block)

    reviews = doc.get("review_snippets")
    if isinstance(reviews, list) and reviews:
        lines.append("")
        lines.append("——— What buyers say (snippets) ———")
        for snip in reviews[:5]:
            s = re.sub(r"\s+", " ", str(snip)).strip()[:400]
            if s:
                lines.append(f"• {s}")

    store, url, _, _ = primary_listing(doc)
    seller = doc.get("seller_name") or store
    lines.append("")
    lines.append("——— Supply reference ———")
    if seller:
        lines.append(_line("Primary source", seller) or "")
    if url:
        lines.append(_line("Reference listing", url) or "")
    notes = (doc.get("notes") or "").strip()
    if notes and "not published" not in notes.lower():
        lines.append(notes)
    elif notes:
        lines.append(
            "Reference price from international digital stores; listing prepared for "
            "Yandex Market with the details above."
        )

    text = "\n".join(l for l in lines if l is not None)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > MAX_LEN:
        text = text[: MAX_LEN - 3].rsplit("\n", 1)[0] + "..."
    return text


_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.I)


def strip_urls_for_yandex(text: str) -> str:
    if not text:
        return ""
    lines: list[str] = []
    for line in text.splitlines():
        if re.search(r"reference listing|primary source|supply reference", line, re.I):
            continue
        cleaned = _URL_RE.sub("", line).strip()
        if cleaned:
            lines.append(cleaned)
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return out


def build_yandex_market_description(doc: dict) -> str:
    """Buyer text for Yandex ``description`` — no URLs or supplier listing links."""
    raw = build_buyer_rich_text(doc)
    parts = raw.split("——— Supply reference ———")
    body = parts[0].strip()
    return strip_urls_for_yandex(body)


def apply_rich_listing_text(doc: dict) -> dict:
    """Set ``listing_rich_text`` (staff) and ``yandex_offer.description`` (Market, no links)."""
    rich = build_buyer_rich_text(doc)
    yandex_desc = build_yandex_market_description(doc)
    doc["listing_rich_text"] = rich
    doc["yandex_market_description"] = yandex_desc
    yd = doc.get("yandex_offer")
    if not isinstance(yd, dict):
        yd = {}
        doc["yandex_offer"] = yd
    yd["description"] = yandex_desc
    if doc.get("name"):
        yd["name"] = doc["name"]
    return doc