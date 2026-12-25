#!/usr/bin/env python3
"""Remove junk harvest rows (CSS assets, shop category URLs) from catalog + state.

Default is dry-run. Pass --apply to delete folders and rewrite state JSON.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1]
if str(_PKG) not in sys.path:
    sys.path.insert(0, str(_PKG))

from harvest.junk_listings import junk_catalog_reason, junk_url_reason
from paths import DATA_DIR, iter_product_json_files, resolve_products_dir


def _prune_parents(start: Path, products_root: Path) -> None:
    cur = start
    while cur != products_root and cur.is_relative_to(products_root):
        if cur.exists() and cur.is_dir() and not any(cur.iterdir()):
            cur.rmdir()
            cur = cur.parent
        else:
            break


def _clean_state_file(path: Path, *, apply: bool) -> tuple[int, int]:
    if not path.is_file():
        return 0, 0
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    removed = 0
    sid = path.name.replace("_listing_ids.json", "").replace("_done.json", "")

    if isinstance(data, list):
        kept: list[str] = []
        for item in data:
            url = str(item)
            if junk_url_reason(url, site_id=sid):
                removed += 1
            else:
                kept.append(url)
        if apply and removed:
            path.write_text(json.dumps(sorted(kept), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return removed, len(kept)

    if isinstance(data, dict):
        kept_map: dict[str, str] = {}
        for k, v in data.items():
            url = k if str(k).startswith("http") else str(v)
            if junk_url_reason(url, site_id=sid) or junk_url_reason(str(k), site_id=sid):
                removed += 1
            else:
                kept_map[str(k)] = v
        if apply and removed:
            path.write_text(json.dumps(kept_map, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return removed, len(kept_map)

    return 0, 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Report only (default)")
    group.add_argument("--apply", action="store_true", help="Delete folders and patch state files")
    parser.add_argument("--sample", type=int, default=15, help="Sample paths to print per bucket")
    args = parser.parse_args()
    apply = bool(args.apply)

    products_root = resolve_products_dir()
    reasons: Counter[str] = Counter()
    to_remove: list[tuple[str, Path]] = []

    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        reason = junk_catalog_reason(doc, pf)
        if reason:
            reasons[reason] += 1
            to_remove.append((reason, pf.parent))

    print(f"products_root: {products_root}")
    print(f"junk variant folders: {len(to_remove)}")
    for reason, count in reasons.most_common():
        print(f"  {reason}: {count}")

    printed: Counter[str] = Counter()
    for reason, folder in sorted(to_remove, key=lambda x: str(x[1])):
        if printed[reason] >= args.sample:
            continue
        print(f"  sample [{reason}]: {folder}")
        printed[reason] += 1

    state_removed = 0
    for path in sorted(DATA_DIR.glob("*_done.json")):
        n, kept = _clean_state_file(path, apply=apply)
        if n:
            print(f"state {path.name}: would_remove={n} kept={kept}" if not apply else f"state {path.name}: removed={n} kept={kept}")
            state_removed += n
    for path in sorted(DATA_DIR.glob("*_listing_ids.json")):
        n, kept = _clean_state_file(path, apply=apply)
        if n:
            print(f"state {path.name}: would_remove={n} kept={kept}" if not apply else f"state {path.name}: removed={n} kept={kept}")
            state_removed += n

    if not apply:
        print("\nDry-run only. Re-run with --apply to delete catalog folders and patch state.")
        return 0

    deleted = 0
    for _, folder in to_remove:
        if folder.is_dir():
            shutil.rmtree(folder)
            deleted += 1
            _prune_parents(folder.parent, products_root)

    print(f"\nDeleted {deleted} variant folders; state entries removed: {state_removed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())