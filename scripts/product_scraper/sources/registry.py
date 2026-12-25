"""Resolve CatalogSource classes from config + built-in registry."""
from __future__ import annotations

import json
from pathlib import Path

from paths import CONFIG_DIR, ensure_layout
from sources.base import CatalogSource
from sources.eneba import EnebaSource
from sources.generic_shop import GenericShopSource

_NEW_SHOP_IDS = (
    "startselect",
    "cdkeys",
    "instant_gaming",
    "mmoga",
    "seagm",
    "offgamers",
    "hrk",
    "difmark",
    "playasia",
    "recharge",
    "nuuvem",
)

_BUILTIN: dict[str, type[CatalogSource]] = {
    "eneba": EnebaSource,
    **{sid: GenericShopSource for sid in _NEW_SHOP_IDS},
}


def _load_config() -> dict:
    ensure_layout()
    path = CONFIG_DIR / "sites.json"
    if not path.is_file():
        return {"sources": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _config_row(cfg: dict, source_id: str) -> dict:
    for row in cfg.get("sources", []):
        if row.get("id") == source_id:
            return row
    return {}


def list_sources(*, enabled_only: bool = True, role: str | None = None) -> list[CatalogSource]:
    cfg = _load_config()
    out: list[CatalogSource] = []
    for row in cfg.get("sources", []):
        if enabled_only and not row.get("enabled", True):
            continue
        if role and role not in (row.get("roles") or []):
            continue
        sid = row.get("id")
        if not sid or sid not in _BUILTIN:
            continue
        out.append(_BUILTIN[sid](row))
    if not out and not role:
        out.append(EnebaSource(_config_row(cfg, "eneba")))
    return out


def get_source(source_id: str | None = None) -> CatalogSource:
    cfg = _load_config()
    sid = (source_id or "").strip().lower() or "eneba"
    if sid not in _BUILTIN:
        raise KeyError(f"Unknown source {sid!r}. Known: {', '.join(sorted(_BUILTIN))}")
    return _BUILTIN[sid](_config_row(cfg, sid))