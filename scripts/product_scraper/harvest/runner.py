"""Run any CatalogSource: enumerate listing IDs, download into products/."""
from __future__ import annotations

import time

import scraper
from paths import ensure_catalog_layout, ensure_layout
from collect.filters import CollectFilters, site_matches_filters
from sources.base import CatalogSource, HarvestContext
from sources.site_registry import get_site


class HarvestRunner:
    def __init__(self, source: CatalogSource, *, sleep_seconds: float = 1.5):
        self.source = source
        self.sleep_seconds = sleep_seconds

    def run(
        self,
        *,
        enumerate_target: int | None = None,
        filters: CollectFilters | None = None,
        until_target: bool = False,
        enumerate_attempts: int = 5,
    ) -> None:
        ensure_layout()
        ensure_catalog_layout()
        label = self.source.label
        sid = self.source.source_id
        row = get_site(sid) or self.source.site_config
        if filters and not site_matches_filters(row, filters):
            print(f"=== skip {sid}: outside --kind / --sites filters ===")
            return
        if filters:
            print(f"=== harvest {sid} | {filters.summary()} ===")
        else:
            print(f"=== harvest source={sid} ({label}) kind={self.source.catalog_kind} ===")

        target = int(
            enumerate_target
            or self.source._harvest_cfg().get("enumerate_target")
            or getattr(self.source, "DEFAULT_TARGET", 3000)
        )
        ids = self.source.load_listing_ids() or {}
        need_enum = (not ids) or (until_target and len(ids) < target)
        if ids and not need_enum:
            print(f"Loaded {len(ids)} listing ids from {self.source.listing_ids_file().name}.")
        elif ids and until_target and len(ids) >= target:
            print(
                f"Loaded {len(ids)} listing ids from {self.source.listing_ids_file().name} "
                f"(>= target {target})."
            )
        else:
            attempts = max(1, enumerate_attempts) if until_target else 1
            for attempt in range(1, attempts + 1):
                if until_target and ids and len(ids) >= target:
                    break
                have = len(ids)
                print(
                    f"Enumerating listing ids (attempt {attempt}/{attempts}, "
                    f"have {have}, target {target})..."
                )
                fresh = self.source.enumerate_listing_ids(target=target)
                ids = self.source.load_listing_ids() or fresh or ids
                if not until_target:
                    break
                if len(ids) >= target:
                    print(f"Enumerate reached {len(ids)} ids (target {target}).")
                    break
        if not ids:
            print("No listings to harvest.")
            return

        done = self.source.load_done()
        ctx = HarvestContext(
            seen_keys=scraper.load_existing_keys(),
            done_ids=done,
            filters=filters,
        )
        ok = 0
        for listing_id, name in ids.items():
            if listing_id in ctx.done_ids:
                continue
            kind = (
                filters.primary_catalog_kind(self.source.catalog_kind)
                if filters
                else self.source.catalog_kind
            )
            if filters and not filters.match_listing(
                name=name or listing_id, catalog_kind=kind
            ):
                ctx.done_ids.add(listing_id)
                continue
            try:
                if self.source.harvest_listing(listing_id, ctx):
                    ok += 1
                ctx.done_ids.add(listing_id)
            except Exception as e:
                print(f"[{sid}] FAIL {listing_id}: {repr(e)[:120]}")
            if ok and ok % 10 == 0:
                self.source.save_done(ctx.done_ids)
                print(
                    f"... {ok} new this run, {len(ctx.seen_keys)} unique keys in catalog"
                )
            time.sleep(self.sleep_seconds)
        self.source.save_done(ctx.done_ids)
        print(f"\nDONE {sid}. new={ok} unique_total={len(ctx.seen_keys)}")