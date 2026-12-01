#!/usr/bin/env python3
"""Restore PostgreSQL from JSON export (full-migration folder)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import json as json_lib

from sqlalchemy import inspect, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import engine
import app.models  # noqa: F401

_COLUMN_TYPES_CACHE: Dict[str, Dict[str, str]] = {}


def _column_types(conn, table: str) -> Dict[str, str]:
    if table in _COLUMN_TYPES_CACHE:
        return _COLUMN_TYPES_CACHE[table]
    rows = conn.execute(
        text(
            """
            SELECT column_name, data_type, udt_name
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = :t
            """
        ),
        {"t": table},
    ).mappings()
    types = {}
    for row in rows:
        dt = row["data_type"]
        if dt == "USER-DEFINED":
            dt = row["udt_name"]
        types[row["column_name"]] = dt
    _COLUMN_TYPES_CACHE[table] = types
    return types


def _coerce_cell(pg_type: str, value: Any) -> Any:
    if value is None:
        return None
    pg = (pg_type or "").lower()
    if pg == "boolean":
        if isinstance(value, bool):
            return value
        s = str(value).strip().lower()
        return s in ("1", "t", "true", "yes")
    if pg in ("integer", "bigint", "smallint"):
        return int(value)
    if pg in ("double precision", "real", "numeric"):
        return float(value)
    if pg in ("json", "jsonb"):
        if isinstance(value, str):
            try:
                return json_lib.loads(value)
            except json_lib.JSONDecodeError:
                return value
        return value
    return value

# Association / leaf tables first on truncate; insert order = parents first
INSERT_ORDER = [
    "users",
    "market_stores",
    "store_marketplace_connections",
    "app_settings",
    "email_templates",
    "documentations",
    "marketing_email_templates",
    "products",
    "product_cost_history",
    "activation_keys",
    "orders",
    "clients",
    "client_products",
    "order_assignments",
    "chat_message_senders",
    "chat_read_status",
    "extra_costs",
]


def _table_names() -> List[str]:
    return sorted(inspect(engine).get_table_names(schema="public"))


def _load_table_json(directory: Path, table: str) -> List[Dict[str, Any]]:
    path = directory / f"{table}.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("rows") or []


def _insert_rows(conn, table: str, rows: List[Dict[str, Any]]) -> int:
    if not rows:
        return 0
    col_types = _column_types(conn, table)
    cols = list(rows[0].keys())
    col_list = ", ".join(f'"{c}"' for c in cols)
    placeholders = ", ".join(f":{c}" for c in cols)
    sql = text(f'INSERT INTO "{table}" ({col_list}) VALUES ({placeholders})')
    for row in rows:
        payload = {c: _coerce_cell(col_types.get(c, ""), row.get(c)) for c in cols}
        conn.execute(sql, payload)
    return len(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "backup_dir",
        type=Path,
        help="Path to full-migration folder (contains *.json per table)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm destructive TRUNCATE CASCADE",
    )
    args = parser.parse_args()
    if not args.yes:
        print("Refusing to run without --yes (truncates all application tables)")
        return 1

    mig_dir = args.backup_dir
    if mig_dir.name != "full-migration" and (mig_dir / "full-migration").is_dir():
        mig_dir = mig_dir / "full-migration"

    tables = _table_names()
    insert_order = [t for t in INSERT_ORDER if t in tables]
    for t in tables:
        if t not in insert_order:
            insert_order.append(t)

    with engine.begin() as conn:
        conn.execute(text("SET session_replication_role = 'replica';"))
        quoted = ", ".join(f'"{t}"' for t in tables)
        conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))
        print(f"Truncated {len(tables)} tables")

        total = 0
        for table in insert_order:
            rows = _load_table_json(mig_dir, table)
            if not rows:
                continue
            n = _insert_rows(conn, table, rows)
            total += n
            print(f"  inserted {table}: {n}")
        conn.execute(text("SET session_replication_role = 'origin';"))

    with engine.begin() as conn:
        for table in tables:
            try:
                conn.execute(
                    text(
                        f"""
                        SELECT setval(
                            pg_get_serial_sequence('"{table}"', 'id'),
                            COALESCE((SELECT MAX(id) FROM "{table}"), 1),
                            (SELECT COUNT(*) > 0 FROM "{table}")
                        )
                        """
                    )
                )
            except Exception:
                pass

    print(f"Restore complete ({total} rows inserted)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())