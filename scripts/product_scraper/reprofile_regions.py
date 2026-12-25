"""Re-scan catalog product.json for region_signals / unique_key; optional folder moves."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from catalog_enrich import enrich_product_dict
from paths import DATA_DIR, iter_product_json_files, ensure_layout
from region_extract import collect_text_from_doc

MANIFEST = DATA_DIR / "rekey_manifest.jsonl"


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich region_signals on all product.json files")
    parser.add_argument("--apply", action="store_true", help="Write JSON updates to disk")
    parser.add_argument(
        "--move-folders",
        action="store_true",
        help="Move product folders when variant path changes (requires --apply)",
    )
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    ensure_layout()

    changed = 0
    region_fixes = 0
    moves = 0
    manifest_lines = []
    files = sorted(iter_product_json_files())
    for i, pf in enumerate(files):
        if args.limit and i >= args.limit:
            break
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        old_key = doc.get("unique_key")
        old_region = doc.get("region")
        old_rich = doc.get("listing_rich_text")
        enrich_product_dict(doc)
        rich_changed = doc.get("listing_rich_text") != old_rich
        key_changed = doc.get("unique_key") != old_key
        region_changed = doc.get("region") != old_region
        if rich_changed or key_changed or region_changed:
            changed += 1
        if region_changed:
            region_fixes += 1
        if not args.apply:
            continue
        if key_changed or region_changed:
            doc["_crossref_force"] = True
        dest_dir = pf.parent
        from catalog_identity import identity_axes_from_doc, variant_name_from_axes

        new_variant = variant_name_from_axes(identity_axes_from_doc(doc))
        new_dest = dest_dir.parent / new_variant
        pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.move_folders and new_dest != dest_dir and not new_dest.exists():
            shutil.move(str(dest_dir), str(new_dest))
            moves += 1
            manifest_lines.append(
                json.dumps({"from": str(dest_dir), "to": str(new_dest), "unique_key": doc["unique_key"]})
            )

    if manifest_lines:
        MANIFEST.write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    print(
        f"reprofile: files={len(files)} changed={changed} region_fixes={region_fixes} "
        f"moves={moves} apply={args.apply}"
    )


if __name__ == "__main__":
    main()