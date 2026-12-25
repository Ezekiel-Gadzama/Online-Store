"""Rename catalog ``images/`` folders to ``media/`` and fix ``product.json`` paths."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from catalog_media import migrate_product_dir
from paths import iter_product_json_files


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate images/ → media/ for all catalog products")
    parser.add_argument("--apply", action="store_true", help="Perform renames (default dry-run)")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    dry_run = not args.apply

    totals = {"renamed_dir": 0, "merged_files": 0, "json_fixed": 0, "products": 0}
    files = sorted(iter_product_json_files())
    for i, pf in enumerate(files):
        if args.limit is not None and i >= args.limit:
            break
        stats = migrate_product_dir(pf.parent, dry_run=dry_run)
        if any(stats.values()):
            totals["products"] += 1
        for k in ("renamed_dir", "merged_files", "json_fixed"):
            totals[k] += stats.get(k, 0)

    print(
        f"migrate_images_to_media: catalog_files={len(files)} touched={totals['products']} "
        f"renamed_dir={totals['renamed_dir']} merged_files={totals['merged_files']} "
        f"json_fixed={totals['json_fixed']} apply={args.apply}"
    )


if __name__ == "__main__":
    main()