"""Long jobs: 11 new shops harvest + full crossref (Eneba-style background pipeline).

Prerequisites:
  1. AdGuard VPN HTTP proxy on 127.0.0.1:8118 (non-Russia egress)
  2. pip install websocket-client
  3. python run_chrome_daemon.py start

Example (background in PowerShell):
  $env:PYTHONUNBUFFERED=1
  python -u run_shop_handoff.py --harvest-only 2>&1 | Tee-Object state/logs/shop_handoff.log
"""
from __future__ import annotations

import argparse
import os
import sys

os.environ.setdefault("CROSSREF_RESUME_FILE", "crossref_resume_full.json")
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from paths import ensure_layout, log_file

ensure_layout()
LOG_PATH = log_file("shop_handoff.log")


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--harvest-only", action="store_true")
    parser.add_argument("--crossref-only", action="store_true")
    parser.add_argument("--skip-daemon", action="store_true", help="Use one-shot Chrome per URL")
    parser.add_argument("--enumerate-target", type=int, default=500)
    parser.add_argument(
        "--until-target",
        action="store_true",
        help="Re-enumerate until listing id count reaches --enumerate-target",
    )
    parser.add_argument(
        "--enumerate-attempts",
        type=int,
        default=5,
        help="Max enumerate passes per shop with --until-target",
    )
    parser.add_argument(
        "--site",
        action="append",
        dest="sites",
        metavar="SID",
        help="Harvest only these site ids (repeatable)",
    )
    parser.add_argument(
        "--enumerate-only",
        action="store_true",
        help="Only grow listing id files; skip per-product harvest",
    )
    args = parser.parse_args()

    if not args.skip_daemon:
        os.environ.setdefault("CHROME_USE_DAEMON", "1")
        import chrome_daemon

        if not chrome_daemon.is_running():
            log("starting background Chrome (proxy 8118)...")
            if not chrome_daemon.start_daemon():
                log("WARN: daemon start failed; falling back to one-shot chrome_fetch")

    if not args.crossref_only:
        log("=== Phase A: harvest 11 new shops ===")
        from harvest.runner import HarvestRunner
        from sources.registry import get_source

        default_shops = (
            "startselect", "cdkeys", "instant_gaming", "mmoga", "seagm", "offgamers",
            "hrk", "difmark", "playasia", "recharge", "nuuvem",
        )
        shops = tuple(args.sites) if args.sites else default_shops
        if args.enumerate_only:
            from harvest.shop_enumerate import enumerate_shop

            for sid in shops:
                log(f"--- enumerate only {sid} target={args.enumerate_target} ---")
                try:
                    src = get_source(sid)
                    existing = src.load_listing_ids() or {}
                    attempts = max(1, args.enumerate_attempts) if args.until_target else 1
                    for attempt in range(1, attempts + 1):
                        if len(existing) >= args.enumerate_target:
                            break
                        log(f"{sid} enumerate {attempt}/{attempts} have={len(existing)}")
                        existing = enumerate_shop(
                            sid, args.enumerate_target, existing=existing
                        )
                        src.save_listing_ids(existing)
                    log(f"{sid} saved {len(existing)} listing ids")
                except Exception as e:
                    log(f"FAIL enumerate {sid}: {e!r}")
        else:
            for sid in shops:
                log(f"--- harvest {sid} target={args.enumerate_target} ---")
                try:
                    HarvestRunner(get_source(sid)).run(
                        enumerate_target=args.enumerate_target,
                        until_target=args.until_target,
                        enumerate_attempts=args.enumerate_attempts,
                    )
                except Exception as e:
                    log(f"FAIL {sid}: {e!r}")

    if not args.harvest_only:
        log("=== Phase B: full crossref (crossref_resume_full.json) ===")
        os.environ.setdefault("CROSSREF_RESUME_FILE", "crossref_resume_full.json")
        import crossref

        crossref.run_crossref(reset_resume=os.environ.get("CROSSREF_RESET") == "1")

    log("=== shop handoff complete ===")


if __name__ == "__main__":
    main()