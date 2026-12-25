"""Enumerate each shop with a small target and print counts (dev)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from harvest.shop_enumerate import _SITE_PLANS, enumerate_shop


def main() -> None:
    target = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    shops = (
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
    os.environ.setdefault("CHROME_USE_DAEMON", "1")
    for sid in shops:
        seed = (_SITE_PLANS.get(sid, {}).get("chrome_seeds") or [""])[0]
        print(f"--- {sid} seed={seed}", flush=True)
        try:
            ids = enumerate_shop(sid, target, existing={})
            print(f"{sid}: {len(ids)} unique urls", flush=True)
            for u in list(ids.keys())[:2]:
                print(f"  sample: {u}", flush=True)
        except Exception as e:
            print(f"{sid}: ERR {e!r}", flush=True)


if __name__ == "__main__":
    main()