"""Harvest 11 digital shops; re-enumerate until ~500 listing ids per shop."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from paths import data_file, ensure_layout, log_file  # noqa: E402

# Working/partial shops first; CF-heavy shops last (each can burn many minutes).
SHOPS = (
    "instant_gaming",
    "mmoga",
    "playasia",
    "recharge",
    "nuuvem",
    "startselect",
    "cdkeys",
    "seagm",
    "offgamers",
    "hrk",
    "difmark",
)

PROGRESS_PATH = log_file("harvest_500_progress.json")


def _shop_stats(sid: str) -> dict:
    listing_path = data_file(f"{sid}_listing_ids.json")
    done_path = data_file(f"{sid}_done.json")
    listing_count = 0
    done_count = 0
    if listing_path.is_file():
        try:
            data = json.loads(listing_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                listing_count = len(data)
        except Exception:
            pass
    if done_path.is_file():
        try:
            done_count = len(json.loads(done_path.read_text(encoding="utf-8")))
        except Exception:
            pass
    return {"listing_count": listing_count, "done_count": done_count, "last_error": None}


def write_progress(*, shop_errors: dict[str, str] | None = None) -> None:
    shop_errors = shop_errors or {}
    shops = {}
    for sid in SHOPS:
        row = _shop_stats(sid)
        if sid in shop_errors:
            row["last_error"] = shop_errors[sid]
        shops[sid] = row
    payload = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "shops": shops,
    }
    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--enumerate-target", type=int, default=500)
    parser.add_argument("--enumerate-attempts", type=int, default=5)
    parser.add_argument("--skip-daemon", action="store_true")
    parser.add_argument(
        "--enumerate-only",
        action="store_true",
        help="Only grow listing id files; skip per-product harvest",
    )
    args = parser.parse_args()

    ensure_layout()
    if not args.skip_daemon:
        os.environ.setdefault("CHROME_USE_DAEMON", "1")
        import chrome_daemon

        if not chrome_daemon.is_running():
            print("starting Chrome daemon…", flush=True)
            chrome_daemon.start_daemon()

    from harvest.runner import HarvestRunner
    from harvest.shop_enumerate import enumerate_shop
    from sources.registry import get_source

    errors: dict[str, str] = {}
    write_progress()

    def grow_listing_ids(sid: str) -> None:
        src = get_source(sid)
        existing = src.load_listing_ids() or {}
        for attempt in range(1, max(1, args.enumerate_attempts) + 1):
            if len(existing) >= args.enumerate_target:
                break
            print(
                f"  enumerate {attempt}/{args.enumerate_attempts} have={len(existing)}",
                flush=True,
            )
            existing = enumerate_shop(sid, args.enumerate_target, existing=existing)
            src.save_listing_ids(existing)
        print(f"  saved {len(existing)} listing ids", flush=True)

    # Grow every shop to target before any deep harvest (avoid one shop blocking the rest).
    print("=== Phase 1: enumerate all shops to listing target ===", flush=True)
    for sid in SHOPS:
        stats = _shop_stats(sid)
        if stats["listing_count"] >= args.enumerate_target:
            continue
        print(f"=== enumerate {sid} target={args.enumerate_target} ===", flush=True)
        try:
            grow_listing_ids(sid)
        except Exception as e:
            errors[sid] = repr(e)[:200]
            print(f"FAIL enumerate {sid}: {errors[sid]}", flush=True)
        write_progress(shop_errors=errors)

    if args.enumerate_only:
        write_progress(shop_errors=errors)
        print(f"progress: {PROGRESS_PATH}", flush=True)
        return

    print("=== Phase 2: harvest products per shop ===", flush=True)
    for sid in SHOPS:
        print(f"=== harvest {sid} target={args.enumerate_target} ===", flush=True)
        try:
            HarvestRunner(get_source(sid)).run(
                enumerate_target=args.enumerate_target,
                until_target=True,
                enumerate_attempts=args.enumerate_attempts,
            )
        except Exception as e:
            errors[sid] = repr(e)[:200]
            print(f"FAIL {sid}: {errors[sid]}", flush=True)
        write_progress(shop_errors=errors)

    write_progress(shop_errors=errors)
    print(f"progress: {PROGRESS_PATH}", flush=True)


if __name__ == "__main__":
    main()