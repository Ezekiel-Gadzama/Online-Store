"""Load site entries from config/sites.json (roles, labels, handlers)."""
from __future__ import annotations

import json
from pathlib import Path

from paths import CONFIG_DIR, ensure_layout

ROLE_HARVEST = "harvest"
ROLE_DISCOVER = "discover"
ROLE_DISCOVER_RU = "discover_ru"
ROLE_CROSSREF = "crossref"


def load_sites() -> list[dict]:
    ensure_layout()
    path = CONFIG_DIR / "sites.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    sites = data.get("sources", [])
    return sites if isinstance(sites, list) else []


def get_site(site_id: str) -> dict | None:
    sid = (site_id or "").strip().lower()
    for row in load_sites():
        if str(row.get("id", "")).lower() == sid:
            return row
    return None


def sites_with_role(role: str, *, enabled_only: bool = True) -> list[dict]:
    out: list[dict] = []
    for row in load_sites():
        if enabled_only and not row.get("enabled", True):
            continue
        roles = row.get("roles") or []
        if role in roles:
            out.append(row)
    return out


def discover_label(row: dict) -> str:
    """Name passed to store_discover.run_discover (must match its dispatch table)."""
    return str(row.get("discover_as") or row.get("label") or row.get("id"))