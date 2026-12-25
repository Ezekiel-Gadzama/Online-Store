"""Remove Wildberries placeholder catalog rows (wildberriesdetailaspx stubs).

Uses ``catalog_fields.is_wildberries_stub_listing`` — only deletes matching directories.

Log: ``_tmp/delete_wb_stubs.log``
Manifest: ``_tmp/wb_stubs_deleted.jsonl`` (one JSON object per deleted dir, apply only)

Example::

  # Default catalog: <repo>/products (paths.py). Optional override:
  # $env:ONLINE_STORE_PRODUCTS = '<repo>\\products'
  python delete_wildberries_stubs.py
  python delete_wildberries_stubs.py --apply
"""
from __future__ import annotations

import argparse
import datetime
import json
import shutil
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent
REPO = PKG.parent.parent
sys.path.insert(0, str(PKG))

from catalog_fields import is_wildberries_stub_listing  # noqa: E402
from paths import ensure_layout, iter_product_json_files, resolve_products_dir  # noqa: E402

LOG_PATH = REPO / "_tmp" / "delete_wb_stubs.log"
MANIFEST_PATH = REPO / "_tmp" / "wb_stubs_deleted.jsonl"


def _log(msg: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.datetime.now(datetime.timezone.utc).isoformat()} {msg}\n"
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line)
    print(msg, flush=True)


def collect_stubs() -> list[tuple[Path, Path, str]]:
    """Return (product_json, product_dir, unique_key) for each stub."""
    stubs: list[tuple[Path, Path, str]] = []
    for pf in sorted(iter_product_json_files()):
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception as exc:
            _log(f"skip_unreadable {pf}: {exc}")
            continue
        if not is_wildberries_stub_listing(doc):
            continue
        product_dir = pf.parent
        key = str(doc.get("unique_key") or "")
        stubs.append((pf, product_dir, key))
    return stubs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Delete Wildberries stub product directories from catalog"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete stub directories (default: dry-run only)",
    )
    args = parser.parse_args()
    dry = not args.apply

    ensure_layout()
    products_root = resolve_products_dir()
    _log(f"start dry_run={dry} products_root={products_root}")

    stubs = collect_stubs()
    _log(f"stub_count={len(stubs)}")

    if dry:
        for _pf, product_dir, key in stubs[:20]:
            _log(f"would_delete {key} dir={product_dir}")
        if len(stubs) > 20:
            _log(f"... and {len(stubs) - 20} more")
        return

    deleted = 0
    errors = 0
    with MANIFEST_PATH.open("a", encoding="utf-8") as manifest:
        for pf, product_dir, key in stubs:
            if not pf.is_file():
                _log(f"skip_gone_json {key} {pf}")
                continue
            try:
                doc = json.loads(pf.read_text(encoding="utf-8"))
            except Exception as exc:
                _log(f"error_read {key} {pf}: {exc}")
                errors += 1
                continue
            if not is_wildberries_stub_listing(doc):
                _log(f"skip_not_stub {key} {product_dir}")
                continue
            try:
                shutil.rmtree(product_dir)
            except Exception as exc:
                _log(f"error_delete {key} {product_dir}: {exc}")
                errors += 1
                continue
            row = {
                "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "unique_key": key,
                "product_dir": str(product_dir),
                "product_json": str(pf),
            }
            manifest.write(json.dumps(row, ensure_ascii=False) + "\n")
            _log(f"deleted {key} dir={product_dir}")
            deleted += 1

    _log(f"done deleted={deleted} errors={errors} manifest={MANIFEST_PATH}")


if __name__ == "__main__":
    main()