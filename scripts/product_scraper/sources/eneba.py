"""Plugin for eneba.com only (Apollo category pages + product detail).

Other shops get their own module, e.g. ``sources/kinguin.py`` — they do not
reuse this file; they reuse ``CatalogSource`` and ``HarvestRunner``.

Eneba PLP region facet (store category pages):
- Apollo products carry ``regions[].code`` (e.g. ``argentina``, ``united_states``).
- The store sidebar filter uses facet slug ``regions``; SSR honors the same codes in the
  query string as ``?regions=<code>&page=N`` (see ``dev/artifacts/apollo_state.json``).
- Optional ``harvest.plp_region_filters`` in ``config/sites.json`` re-walks each category
  for those codes so country-specific slugs surface beyond the unfiltered PLP default.
  Listing scrape stays ``fetch_page`` (VPS / allorigins) — no laptop browser.
"""
from __future__ import annotations

import time
import urllib.parse

import scraper
from paths import data_file
from sources.base import CatalogSource, HarvestContext

_DEFAULT_CATEGORY_PATHS = (
    "store/games",
    "store/software",
    "store/e-gift-cards",
    "store/gaming-gift-cards",
    "store/subscriptions",
    "store/steam-accounts",
)


class EnebaSource(CatalogSource):
    DEFAULT_TARGET = 3000

    @property
    def source_id(self) -> str:
        return "eneba"

    @property
    def label(self) -> str:
        return str(self.site_config.get("label") or "Eneba")

    @property
    def catalog_kind(self) -> str:
        return str(self.site_config.get("catalog_kind") or "digital")

    def _base_url(self) -> str:
        return str(self.site_config.get("base_url") or "https://www.eneba.com").rstrip("/")

    def _category_paths(self) -> tuple[str, ...]:
        h = self._harvest_cfg()
        paths = h.get("category_paths")
        if isinstance(paths, list) and paths:
            return tuple(str(p) for p in paths)
        return _DEFAULT_CATEGORY_PATHS

    def _pages_per_category(self) -> int:
        return int(self._harvest_cfg().get("pages_per_category") or 60)

    def _plp_region_codes(self) -> tuple[str | None, ...]:
        """Region facet codes for extra PLP passes (None = unfiltered default)."""
        h = self._harvest_cfg()
        raw = h.get("plp_region_filters")
        if not isinstance(raw, list) or not raw:
            return (None,)
        codes = tuple(
            str(x).strip().lower().replace(" ", "_")
            for x in raw
            if str(x).strip()
        )
        if not codes:
            return (None,)
        if h.get("plp_include_unfiltered", True):
            return (None,) + codes
        return codes

    def _region_query_param(self) -> str:
        return str(self._harvest_cfg().get("plp_region_query_param") or "regions")

    def _listing_page_url(self, base: str, cat: str, page: int, region_code: str | None) -> str:
        url = f"{base}/{cat}?page={page}"
        if region_code:
            param = self._region_query_param()
            url += f"&{urllib.parse.quote(param)}={urllib.parse.quote(region_code)}"
        return url

    def listing_ids_file(self):
        legacy = data_file("slugs.json")
        if legacy.is_file():
            return legacy
        return super().listing_ids_file()

    def done_file(self):
        legacy = data_file("done_slugs.json")
        if legacy.is_file() or not super().done_file().is_file():
            return legacy
        return super().done_file()

    def enumerate_listing_ids(self, *, target: int | None = None) -> dict[str, str]:
        h = self._harvest_cfg()
        goal = int(target or h.get("enumerate_target") or self.DEFAULT_TARGET)
        base = self._base_url()
        slugs: dict[str, str] = {}
        page_tries = 3

        def _fetch_list_page(url: str) -> str | None:
            for attempt in range(page_tries):
                try:
                    html = scraper.fetch_page(url, timeout=90, tries=1)
                    if not html or len(html) < 10000:
                        raise RuntimeError("short html")
                    apollo = scraper.extract_apollo(html)
                    if not apollo:
                        raise RuntimeError("no apollo")
                    prods = {k: v for k, v in apollo.items() if k.startswith("Product::")}
                    if not prods:
                        raise RuntimeError("no products")
                    return html
                except Exception as e:
                    print(
                        f"[{self.source_id}] {url} try {attempt + 1}/{page_tries} "
                        f"{repr(e)[:80]}"
                    )
                    time.sleep(3 + attempt * 2)
            return None

        for region_code in self._plp_region_codes():
            region_tag = region_code or "default"
            for cat in self._category_paths():
                consecutive_failures = 0
                for page in range(1, self._pages_per_category() + 1):
                    url = self._listing_page_url(base, cat, page, region_code)
                    html = _fetch_list_page(url)
                    if html is None:
                        consecutive_failures += 1
                        print(
                            f"[{self.source_id}] [{region_tag}] {url} skip page after retries"
                        )
                        if consecutive_failures >= 8:
                            print(
                                f"[{self.source_id}] [{region_tag}] {cat} too many failures, "
                                "next category"
                            )
                            break
                        continue
                    apollo = scraper.extract_apollo(html)
                    prods = {k: v for k, v in apollo.items() if k.startswith("Product::")}
                    if not prods:
                        consecutive_failures += 1
                        if consecutive_failures >= 3:
                            break
                        continue
                    consecutive_failures = 0
                    added = 0
                    for _k, v in prods.items():
                        if isinstance(v, dict) and v.get("slug"):
                            slugs[v["slug"]] = v.get("name") or v["slug"]
                            added += 1
                    print(
                        f"[{self.source_id}] [{region_tag}] {url} -> {added} "
                        f"(total {len(slugs)})"
                    )
                    time.sleep(1)
                    if len(slugs) >= goal:
                        break
                if len(slugs) >= goal:
                    break
            if len(slugs) >= goal:
                break
        self.save_listing_ids(slugs)
        return slugs

    def harvest_listing(self, listing_id: str, ctx: HarvestContext) -> bool:
        kind = self.catalog_kind
        if ctx.filters:
            kind = ctx.filters.primary_catalog_kind(self.catalog_kind)
        doc = scraper.process_slug(
            listing_id,
            ctx.seen_keys,
            catalog_kind=kind,
            filters=ctx.filters,
        )
        return doc is not None