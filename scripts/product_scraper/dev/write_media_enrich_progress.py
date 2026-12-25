"""Write state/logs/media_enrich_progress.json from catalog + per-worker resumes."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from enrich_product_media import MIN_TOTAL_MEDIA, MIN_VIDEOS, media_quota_met  # noqa: E402
from paths import DATA_DIR, LOG_DIR, PRODUCTS_DIR, log_file  # noqa: E402


def _resume_keys(worker_id: int) -> set[str]:
    p = DATA_DIR / f"media_enrich_resume_w{worker_id}.json"
    if not p.is_file():
        return set()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return set(data.get("done_keys") or [])
    except Exception:
        return set()


def main() -> None:
    complete = partial = empty = errors = 0
    for pj in PRODUCTS_DIR.rglob("product.json"):
        try:
            doc = json.loads(pj.read_text(encoding="utf-8"))
        except Exception:
            errors += 1
            continue
        product_dir = pj.parent
        imgs_vids_disk = product_dir / "media"
        if media_quota_met(product_dir, doc):
            complete += 1
        elif imgs_vids_disk.is_dir() and any(imgs_vids_disk.iterdir()):
            partial += 1
        else:
            empty += 1

    total = complete + partial + empty + errors
    run_union: set[str] = set()
    per_worker: dict[str, int] = {}
    for wid in range(3):
        keys = _resume_keys(wid)
        per_worker[str(wid)] = len(keys)
        run_union |= keys

    workers_path = log_file("media_enrich_workers.json")
    workers_meta: dict = {}
    if workers_path.is_file():
        try:
            workers_meta = json.loads(workers_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    now_utc = datetime.now(timezone.utc)
    now_msk = now_utc.astimezone(ZoneInfo("Europe/Moscow"))
    payload = {
        "updated_at": now_msk.strftime("%Y-%m-%d %H:%M:%S MSK"),
        "updated_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "products_root": str(PRODUCTS_DIR),
        "quota": {"min_total_media": MIN_TOTAL_MEDIA, "min_videos": MIN_VIDEOS},
        "catalog": {
            "total": total,
            "complete": complete,
            "partial": partial,
            "empty": empty,
            "errors": errors,
            "remaining_below_quota": total - complete - errors,
        },
        "this_run": {
            "processed_union": len(run_union),
            "per_worker_done_keys": per_worker,
            "not_yet_in_resumes": max(0, total - errors - len(run_union)),
        },
        "workers": workers_meta,
    }
    out = LOG_DIR / "media_enrich_progress.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(out)
    print(
        f"complete={complete} partial={partial} empty={empty} "
        f"run_processed={len(run_union)} remaining_quota={total - complete - errors}"
    )


if __name__ == "__main__":
    main()