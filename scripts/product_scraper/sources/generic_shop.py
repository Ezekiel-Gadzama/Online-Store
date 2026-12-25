"""Harvest CatalogSource for configured third-party shops (Startselect, CDKeys, …)."""
from __future__ import annotations

import re

import scraper
from catalog_identity import infer_variants_from_title, merge_harvest_variants
from purchasable_amount import detect_from_html
from catalog_save import load_catalog_url_index, save_shop_listing
from harvest.shop_enumerate import enumerate_shop
from sources.base import CatalogSource, HarvestContext


def _parse_money(raw: str) -> float | None:
    s = (raw or "").strip().replace(",", ".")
    if not s or s == ".":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _guess_price_currency(html: str) -> tuple[float | None, str]:
    if not html:
        return None, "EUR"
    m = re.search(r'(?:€|EUR)\s*([\d.,]+)', html)
    if m:
        p = _parse_money(m.group(1))
        if p is not None:
            return p, "EUR"
    m = re.search(r'\$\s*([\d.,]+)', html)
    if m:
        p = _parse_money(m.group(1))
        if p is not None:
            return p, "USD"
    m = re.search(r'£\s*([\d.,]+)', html)
    if m:
        p = _parse_money(m.group(1))
        if p is not None:
            return p, "GBP"
    return None, "EUR"


def _guess_preorder(html: str, title: str) -> tuple[bool, str | None]:
    blob = f"{title} {html or ''}"
    if re.search(r"pre[- ]?order", blob, re.I):
        return True, "PRE-ORDER"
    return False, None


class GenericShopSource(CatalogSource):
    DEFAULT_TARGET = 500

    @property
    def source_id(self) -> str:
        return str(self.site_config.get("id") or "shop")

    @property
    def label(self) -> str:
        return str(self.site_config.get("label") or self.source_id)

    @property
    def catalog_kind(self) -> str:
        return str(self.site_config.get("catalog_kind") or "digital")

    def enumerate_listing_ids(self, *, target: int | None = None) -> dict[str, str]:
        goal = int(target or self._harvest_cfg().get("enumerate_target") or self.DEFAULT_TARGET)
        existing = self.load_listing_ids() or {}
        ids = enumerate_shop(self.source_id, goal, existing=existing)
        if ids:
            self.save_listing_ids(ids)
        return ids

    def harvest_listing(self, listing_id: str, ctx: HarvestContext) -> bool:
        from headless import chrome_fetch
        from harvest.junk_listings import junk_url_reason

        ids = self.load_listing_ids() or {}
        title = ids.get(listing_id, listing_id)
        if listing_id.startswith("http"):
            url = listing_id.split("#title-")[0]
        else:
            url = listing_id
        if url.startswith("http") and junk_url_reason(url, site_id=self.source_id):
            return False
        html = ""
        if not url.startswith("http") or "#title-" not in listing_id:
            html = chrome_fetch(url, virtual_time_ms=20000, timeout=75) or ""
        price, currency = _guess_price_currency(html)
        if price is None and title:
            price, currency = 9.99, "EUR"
        is_po, label = _guess_preorder(html, title or "")
        desc = ""
        if html:
            dm = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', html, re.I)
            if dm:
                desc = dm.group(1)
        if not hasattr(ctx, "_seen_urls"):
            ctx._seen_urls = load_catalog_url_index()  # type: ignore[attr-defined]
        seen_urls = ctx._seen_urls  # type: ignore[attr-defined]
        listing_variants: dict[str, str] = {}
        if "#title-" in listing_id:
            listing_variants["listing_card"] = listing_id.split("#title-", 1)[1][:80]
        harvest_variants = merge_harvest_variants(
            getattr(ctx, "harvest_variants", None),
            listing_variants,
            infer_variants_from_title(title or ""),
        )
        dest = save_shop_listing(
            self.label,
            title or url,
            url,
            price,
            currency,
            ctx.seen_keys,
            seen_urls,
            description=desc,
            is_preorder=is_po,
            status_label=label,
            catalog_kind=self.catalog_kind,
            site_id=self.source_id,
            harvest_variants=harvest_variants or None,
            harvest_listing_id=listing_id if listing_id.startswith("http") else None,
        )
        if dest is not None:
            detected = detect_from_html(html or "", url)
            if detected:
                import json
                from pathlib import Path

                pf = dest / "product.json"
                doc = json.loads(pf.read_text(encoding="utf-8"))
                doc["purchasable_amount"] = detected
                pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        return dest is not None