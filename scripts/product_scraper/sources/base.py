"""Base types for site-specific harvest implementations."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from paths import data_file, default_catalog_kind

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collect.filters import CollectFilters


@dataclass
class HarvestContext:
    """Shared state while harvesting a source."""

    seen_keys: dict[str, Any] = field(default_factory=dict)
    done_ids: set[str] = field(default_factory=set)
    filters: CollectFilters | None = None
    # Default variant axes for this harvest run (e.g. HARVEST_STORE_COUNTRY, platform filter).
    harvest_variants: dict[str, str] = field(default_factory=dict)


class CatalogSource(ABC):
    """One implementation per website (Eneba, Ozon, …).

    Shared orchestration lives in ``harvest/runner.py``, not in subclasses.
  Site-specific URLs, parsers, and category lists belong in each subclass
    and/or ``config/sites.json`` for that site's ``id``.
    """

    def __init__(self, site_config: dict | None = None) -> None:
        self.site_config: dict = site_config or {}

    def _harvest_cfg(self) -> dict:
        raw = self.site_config.get("harvest")
        return raw if isinstance(raw, dict) else {}

    @property
    @abstractmethod
    def source_id(self) -> str:
        ...

    @property
    @abstractmethod
    def label(self) -> str:
        ...

    @property
    def catalog_kind(self) -> str:
        return default_catalog_kind()

    def listing_ids_file(self) -> Path:
        return data_file(f"{self.source_id}_listing_ids.json")

    def done_file(self) -> Path:
        return data_file(f"{self.source_id}_done.json")

    @abstractmethod
    def enumerate_listing_ids(self, *, target: int) -> dict[str, str]:
        """Return mapping id -> display name/title."""

    @abstractmethod
    def harvest_listing(self, listing_id: str, ctx: HarvestContext) -> bool:
        """Fetch one listing and write product.json. Return True if a new product was saved."""

    def load_listing_ids(self) -> dict[str, str] | None:
        path = self.listing_ids_file()
        if not path.is_file():
            return None
        import json

        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and not data:
            return None
        return data

    def save_listing_ids(self, ids: dict[str, str]) -> None:
        import json

        path = self.listing_ids_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(ids, ensure_ascii=False, indent=1), encoding="utf-8")

    def load_done(self) -> set[str]:
        path = self.done_file()
        if not path.is_file():
            return set()
        import json

        return set(json.loads(path.read_text(encoding="utf-8")))

    def save_done(self, done: set[str]) -> None:
        import json

        path = self.done_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(sorted(done), ensure_ascii=False, indent=1), encoding="utf-8")