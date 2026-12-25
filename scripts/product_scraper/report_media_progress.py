"""Scan catalog and report media-enrich quota progress (stdout + optional log append)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from catalog_media import MEDIA_DIR_NAME, image_dimensions  # noqa: E402
from enrich_product_media import (  # noqa: E402
    MIN_TOTAL_MEDIA,
    MIN_VIDEOS,
    _IMAGE_EXTS,
    _VIDEO_EXTS,
    media_quota_met,
    rewrite_keep_local,
)
from paths import DATA_DIR, iter_product_json_files, resolve_products_dir  # noqa: E402

YANDEX_MIN_SIDE = 200


def _is_usable_image_file(path: Path) -> bool:
    try:
        data = path.read_bytes()[:65536]
    except OSError:
        return False
    dims = image_dimensions(data)
    if dims is None:
        return len(data) >= 8_000
    w, h = dims
    return w >= YANDEX_MIN_SIDE and h >= YANDEX_MIN_SIDE


def _count_disk_images_videos(product_dir: Path) -> tuple[int, int, int]:
    """Return (usable_images_200x200, raw_image_files, video_files)."""
    media_dir = product_dir / MEDIA_DIR_NAME
    if not media_dir.is_dir():
        return 0, 0, 0
    image_paths: list[Path] = []
    vids = 0
    for p in media_dir.iterdir():
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext in _IMAGE_EXTS:
            image_paths.append(p)
        elif ext in _VIDEO_EXTS:
            vids += 1
    raw_imgs = len(image_paths)
    if raw_imgs < 8:
        return raw_imgs, raw_imgs, vids
    usable_imgs = 0
    for p in image_paths:
        if _is_usable_image_file(p):
            usable_imgs += 1
            if usable_imgs >= 8:
                break
    return usable_imgs, raw_imgs, vids


def _listed_counts(product_dir: Path, doc: dict) -> tuple[int, int]:
    return (
        len(rewrite_keep_local(doc.get("images"), product_dir)),
        len(rewrite_keep_local(doc.get("videos"), product_dir)),
    )


def _resume_done_union() -> tuple[set[str], dict[str, int]]:
    per: dict[str, int] = {}
    union: set[str] = set()
    names = ["media_enrich_resume.json"] + [
        f"media_enrich_resume_w{i}.json" for i in range(8)
    ]
    for name in names:
        p = DATA_DIR / name
        if not p.is_file():
            continue
        try:
            keys = set(json.loads(p.read_text(encoding="utf-8")).get("done_keys") or [])
        except Exception:
            keys = set()
        if keys:
            per[name] = len(keys)
            union |= keys
    return union, per


def scan_catalog(*, progress_every: int = 0) -> dict:
    total = imgs8 = vids1 = full_quota = errors = 0
    strict_both = 0
    files = iter_product_json_files()
    n_files = len(files)

    for i, pf in enumerate(files, start=1):
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            errors += 1
            continue
        total += 1
        product_dir = pf.parent
        usable_imgs, _, disk_vids = _count_disk_images_videos(product_dir)
        _, listed_vids = _listed_counts(product_dir, doc)
        vid_count = max(disk_vids, listed_vids)

        if usable_imgs >= 8:
            imgs8 += 1
        if vid_count >= 1:
            vids1 += 1
        if media_quota_met(product_dir, doc):
            full_quota += 1
        if usable_imgs >= 8 and vid_count >= 1:
            strict_both += 1
        if progress_every and i % progress_every == 0:
            print(f"scan: {i}/{n_files} ...", flush=True)

    done_union, per_resume = _resume_done_union()
    remaining = max(0, total - full_quota - errors)

    return {
        "catalog_files": total,
        "json_errors": errors,
        "images_8plus": imgs8,
        "videos_1plus": vids1,
        "full_quota_media_quota_met": full_quota,
        "images_8_and_videos_1": strict_both,
        "remaining_below_quota": remaining,
        "run_done_keys_union": len(done_union),
        "resume_per_file": per_resume,
        "quota": {
            "min_usable_images": MIN_TOTAL_MEDIA,
            "min_image_side_px": YANDEX_MIN_SIDE,
            "min_videos_for_quota": MIN_VIDEOS,
        },
        "products_root": str(resolve_products_dir()),
    }


def format_snapshot(stats: dict, *, when: datetime | None = None) -> str:
    ts = (when or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "timestamp": ts,
        "catalog_files": stats["catalog_files"],
        "images_8plus": stats["images_8plus"],
        "videos_1plus": stats["videos_1plus"],
        "full_quota": stats["full_quota_media_quota_met"],
        "strict_8img_1vid": stats["images_8_and_videos_1"],
        "remaining_below_quota": stats["remaining_below_quota"],
        "run_done_keys": stats["run_done_keys_union"],
        "resume_per_file": stats["resume_per_file"],
        "errors": stats["json_errors"],
        "products_root": stats["products_root"],
        "quota": stats["quota"],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--append-log",
        type=Path,
        default=None,
        help="Append one JSON snapshot line to this log file",
    )
    parser.add_argument("--progress-every", type=int, default=0)
    args = parser.parse_args()

    stats = scan_catalog(progress_every=args.progress_every)
    line = format_snapshot(stats)
    print(line)
    if args.append_log:
        args.append_log.parent.mkdir(parents=True, exist_ok=True)
        with args.append_log.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


if __name__ == "__main__":
    main()