"""Scrape new products into the catalog from any site with role discover / discover_ru."""
from __future__ import annotations

from sources.site_registry import (
    ROLE_DISCOVER,
    ROLE_DISCOVER_RU,
    discover_label,
    get_site,
    sites_with_role,
)
from collect.filters import CollectFilters, site_honors_filters, site_matches_filters
from store_discover import load_catalog_games, run_discover as intl_discover_one


class DiscoverRunner:
    """Add product.json entries for listings not already in the catalog."""

    def run_site(
        self,
        site_id: str,
        limit: int = 500,
        *,
        filters: CollectFilters | None = None,
    ) -> int:
        row = get_site(site_id)
        if not row:
            raise KeyError(f"Unknown site id {site_id!r} in config/sites.json")
        if filters is not None and not site_matches_filters(row, filters):
            print(f"[discover] skip {site_id}: filtered out by --kind / --sites")
            return 0
        if filters is not None and not site_honors_filters(row, filters):
            print(
                f"[discover] warning: {site_id} may not supply all active filters "
                f"({filters.active_filter_ids()}); strict match may skip listings"
            )
        if filters:
            print(f"[discover] {site_id} | {filters.summary()}")
        roles = row.get("roles") or []
        if ROLE_DISCOVER_RU in roles:
            return self._run_ru(site_id, limit, filters=filters)
        if ROLE_DISCOVER in roles:
            label = discover_label(row)
            return intl_discover_one(label, limit, filters=filters)
        raise ValueError(
            f"Site {site_id!r} has no discover role. Add discover or discover_ru in sites.json."
        )

    def run_all(
        self,
        limit_per_site: int = 500,
        *,
        include_ru: bool = True,
        filters: CollectFilters | None = None,
    ) -> dict[str, int]:
        if filters:
            print(f"[discover] filters: {filters.summary()}")
        totals: dict[str, int] = {}
        for row in sites_with_role(ROLE_DISCOVER):
            sid = str(row["id"])
            if filters is not None and not site_matches_filters(row, filters):
                continue
            label = discover_label(row)
            try:
                totals[label] = intl_discover_one(label, limit_per_site, filters=filters)
            except Exception as e:
                print(f"[discover] {sid} ERR {repr(e)[:100]}")
                totals[label] = 0
        if include_ru:
            for row in sites_with_role(ROLE_DISCOVER_RU):
                sid = str(row["id"])
                if filters is not None and not site_matches_filters(row, filters):
                    continue
                label = discover_label(row)
                try:
                    totals[label] = self._run_ru(sid, limit_per_site, filters=filters)
                except Exception as e:
                    print(f"[discover] {sid} ERR {repr(e)[:100]}")
                    totals[label] = 0
        print("discover totals:", totals, flush=True)
        return totals

    def _run_ru(self, site_id: str, limit: int, *, filters: CollectFilters | None = None) -> int:
        import ru_market_discover as ru

        games, keys = load_catalog_games()
        sid = site_id.lower()
        if sid in ("yandex_market", "yandex"):
            return ru.discover_yandex(limit, games, keys, filters=filters)
        if sid == "ozon":
            return ru.discover_ozon(limit, games, keys, filters=filters)
        if sid in ("wildberries", "wb"):
            return ru.discover_wildberries(limit, games, keys, filters=filters)
        raise KeyError(f"No RU discover handler for {site_id!r}")