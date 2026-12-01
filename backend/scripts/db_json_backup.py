#!/usr/bin/env python3
"""Export PostgreSQL tables to JSON files (generic setup vs full migration)."""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import inspect, text

# Ensure app imports work when run from backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import engine
import app.models  # noqa: F401 — register metadata

GENERIC_TABLES = [
    "users",
    "market_stores",
    "store_marketplace_connections",
    "app_settings",
    "email_templates",
    "documentations",
    "marketing_email_templates",
]

REDACT_PATHS = {
    "store_marketplace_connections": {
        "credentials": ["api_token", "client_secret", "oauth_token", "refresh_token"],
    },
    "app_settings": [
        "yandex_api_token",
        "smtp_password",
        "secret_key",
    ],
    "users": [
        "password_reset_token",
        "password_reset_token_expires",
    ],
}


def _json_default(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (dict, list)):
        return value
    return str(value)


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {k: _json_default(v) for k, v in row.items()}


def _redact_row(table: str, row: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(row)
    if table == "store_marketplace_connections" and isinstance(out.get("credentials"), dict):
        creds = out["credentials"]
        for key in REDACT_PATHS["store_marketplace_connections"]["credentials"]:
            if key in creds and creds[key]:
                creds[key] = None
    if table == "app_settings":
        for key in REDACT_PATHS["app_settings"]:
            if out.get(key):
                out[key] = None
    if table == "users":
        for key in REDACT_PATHS["users"]:
            if key in out:
                out[key] = None
    return out


def _all_table_names() -> List[str]:
    insp = inspect(engine)
    return sorted(insp.get_table_names(schema="public"))


def export_tables(table_names: List[str], out_dir: Path, redact: bool) -> Dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: Dict[str, int] = {}
    with engine.connect() as conn:
        for name in table_names:
            result = conn.execute(text(f'SELECT * FROM "{name}"'))
            columns = list(result.keys())
            rows = []
            for mapping in result.mappings():
                row = _serialize_row(dict(mapping))
                if redact:
                    row = _redact_row(name, row)
                rows.append(row)
            payload = {
                "table": name,
                "columns": columns,
                "row_count": len(rows),
                "rows": rows,
            }
            path = out_dir / f"{name}.json"
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            counts[name] = len(rows)
            print(f"  {name}: {len(rows)} rows -> {path.name}")
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Export DB to JSON folders")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(os.environ.get("BACKUP_ROOT", "backups")),
        help="Backup root directory",
    )
    parser.add_argument(
        "--tag",
        default=datetime.utcnow().strftime("%Y%m%d-%H%M%S"),
        help="Backup folder name suffix",
    )
    parser.add_argument(
        "--source-host",
        default=os.environ.get("VPS_HOST", "unknown"),
        help="Label for metadata",
    )
    args = parser.parse_args()

    root = args.root / f"export-{args.tag}"
    generic_dir = root / "generic-setup"
    migration_dir = root / "full-migration"

    print(f"Backup root: {root}")
    print("Export generic-setup (accounts/templates; marketplace API secrets redacted)...")
    generic_counts = export_tables(GENERIC_TABLES, generic_dir, redact=True)

    all_tables = _all_table_names()
    print(f"Export full-migration ({len(all_tables)} tables)...")
    migration_counts = export_tables(all_tables, migration_dir, redact=False)

    meta = {
        "created_at_utc": datetime.utcnow().isoformat() + "Z",
        "source_host": args.source_host,
        "generic_setup": {
            "description": "Fresh test server: logins, stores, templates; set Yandex/SMTP API keys in UI",
            "tables": generic_counts,
        },
        "full_migration": {
            "description": "Clone production: all rows including orders, products, keys, credentials",
            "tables": migration_counts,
        },
    }
    (root / "README.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Done. Metadata: {root / 'README.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())