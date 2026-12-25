"""Enumerate shops and save listing_ids after each attempt (dev)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harvest.shop_enumerate import enumerate_shop  # noqa: E402
from sources.registry import get_source  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("shops", nargs="+", help="site ids")
    parser.add_argument("--target", type=int, default=500)
    parser.add_argument("--attempts", type=int, default=6)
    args = parser.parse_args()
    os.environ.setdefault("CHROME_USE_DAEMON", "1")
    for sid in args.shops:
        src = get_source(sid)
        existing = src.load_listing_ids() or {}
        print(f"=== {sid} start have={len(existing)} ===", flush=True)
        for attempt in range(1, max(1, args.attempts) + 1):
            if len(existing) >= args.target:
                break
            print(f"  attempt {attempt}/{args.attempts} have={len(existing)}", flush=True)
            existing = enumerate_shop(sid, args.target, existing=existing)
            src.save_listing_ids(existing)
            print(f"  saved {len(existing)}", flush=True)
        print(f"=== {sid} done {len(existing)} ===", flush=True)


if __name__ == "__main__":
    main()