"""Scan catalog for identity collisions; rekey / move folders (dry-run by default)."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from catalog_enrich import enrich_product_dict
from catalog_identity import (
    identity_axes_from_doc,
    norm_source_url,
    variant_key_suffix,
    variant_name_from_axes,
)
from paths import DATA_DIR, LOG_DIR, ensure_layout, iter_product_json_files


LOG_FILE = LOG_DIR / "catalog_variant_split.log"
BACKUP_ROOT = DATA_DIR / "catalog_split_backup"


def _log(msg: str, *, fp) -> None:
    line = f"{datetime.now(timezone.utc).isoformat()} {msg}"
    print(line)
    fp.write(line + "\n")
    fp.flush()


def _backup_dir(src: Path, batch_tag: str) -> Path:
    rel = src.name
    parent = src.parent.name
    dest = BACKUP_ROOT / batch_tag / parent / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        shutil.copytree(src, dest, dirs_exist_ok=True)
    return dest


def scan_catalog() -> dict:
    by_url_key: dict[tuple[str, str], list[Path]] = defaultdict(list)
    files = sorted(iter_product_json_files())
    for pf in files:
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        url = norm_source_url(doc.get("source_url"))
        uk = doc.get("unique_key") or ""
        if url:
            by_url_key[(url, uk)].append(pf.parent)
    collisions = {k: v for k, v in by_url_key.items() if len(v) > 1}
    return {"files": len(files), "collisions": len(collisions), "collision_paths": collisions}


def process_file(
    pf: Path,
    *,
    apply: bool,
    move: bool,
    log_fp,
    stats: dict,
    batch_tag: str,
    seen_keys: set[str],
) -> None:
    stats["scanned"] += 1
    try:
        doc = json.loads(pf.read_text(encoding="utf-8"))
    except Exception as e:
        stats["errors"] += 1
        _log(f"ERROR read {pf}: {e}", fp=log_fp)
        return

    old_dir = pf.parent
    old_key = doc.get("unique_key")
    old_name = old_dir.name

    working = json.loads(json.dumps(doc))
    enrich_product_dict(working, skip_rich_listing=True)
    axes = identity_axes_from_doc(working)
    new_variant = variant_name_from_axes(axes)
    new_key = working.get("unique_key")

    needs_json = new_key != old_key or working.get("activation_country") != doc.get("activation_country")
    needs_move = new_variant != old_name

    url = norm_source_url(doc.get("source_url"))
    if url and new_key:
        dup_path_key = (url, new_key)
        if dup_path_key in seen_keys and needs_move:
            stats["skipped"] += 1
            _log(f"SKIP duplicate url+key would collide {url} {new_key} at {old_dir}", fp=log_fp)
            return
        seen_keys.add(dup_path_key)

    if not needs_json and not needs_move:
        stats["skipped"] += 1
        return

    action = []
    if needs_json:
        action.append("rekey")
    if needs_move:
        action.append("move")
    _log(f"PLAN {'+'.join(action)} {old_dir} key {old_key!r} -> {new_key!r} folder -> {new_variant}", fp=log_fp)

    if not apply:
        if needs_move or needs_json:
            stats["would_update"] += 1
        return

    new_parent = old_dir.parent / new_variant
    if new_parent.resolve() == old_dir.resolve():
        (old_dir / "product.json").write_text(
            json.dumps(working, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        stats["updated"] += 1
        return

    if new_parent.exists():
        stats["skipped"] += 1
        _log(f"SKIP target exists {new_parent}", fp=log_fp)
        return

    _backup_dir(old_dir, batch_tag)
    if move:
        shutil.move(str(old_dir), str(new_parent))
        (new_parent / "product.json").write_text(
            json.dumps(working, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        stats["moved"] += 1
    else:
        shutil.copytree(old_dir, new_parent, dirs_exist_ok=True)
        (new_parent / "product.json").write_text(
            json.dumps(working, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        stats["split"] += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Rekey catalog rows for variant/country identity")
    parser.add_argument("--dry-run", action="store_true", help="Plan only (default unless --apply)")
    parser.add_argument("--apply", action="store_true", help="Write changes to disk")
    parser.add_argument("--move-folders", action="store_true", help="Move folders in-place (vs copy split)")
    parser.add_argument("--batch", type=int, default=0, help="Max products to apply per run (0=all)")
    parser.add_argument("--limit", type=int, default=None, help="Scan at most N files")
    parser.add_argument("--scan-only", action="store_true", help="Collision scan only, no per-file plan")
    args = parser.parse_args()
    apply = bool(args.apply)
    dry = not apply
    ensure_layout()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    batch_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    summary = scan_catalog()
    stats = {
        "scanned": 0,
        "would_update": 0,
        "updated": 0,
        "moved": 0,
        "split": 0,
        "skipped": 0,
        "errors": 0,
    }

    with LOG_FILE.open("a", encoding="utf-8") as log_fp:
        _log(
            f"START dry_run={dry} apply={apply} move={args.move_folders} "
            f"files={summary['files']} url_key_collisions={summary['collisions']}",
            fp=log_fp,
        )
        if args.scan_only:
            for (url, uk), paths in list(summary["collision_paths"].items())[:20]:
                _log(f"COLLISION {url} key={uk} paths={paths}", fp=log_fp)
            _log(f"DONE scan_only stats={stats}", fp=log_fp)
            print(stats)
            return

        files = sorted(iter_product_json_files())
        seen: set[tuple[str, str]] = set()
        remaining = args.batch if apply and args.batch > 0 else None
        for i, pf in enumerate(files):
            if args.limit is not None and i >= args.limit:
                break
            if remaining is not None and stats["updated"] + stats["moved"] + stats["split"] >= remaining:
                break
            process_file(
                pf,
                apply=apply and not dry,
                move=args.move_folders,
                log_fp=log_fp,
                stats=stats,
                batch_tag=batch_tag,
                seen_keys=seen,
            )

        _log(f"DONE stats={stats}", fp=log_fp)
    print(json.dumps({"summary_scan": summary, "stats": stats}, indent=2))


if __name__ == "__main__":
    main()