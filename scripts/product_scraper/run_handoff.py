"""Run catalog pipeline: cross-ref all on-disk products, then optional per-store discover."""
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from paths import ensure_layout, log_file

ensure_layout()
LOG_PATH = log_file("handoff_run.log")
STATE = LOG_PATH.parent


def log(msg):
    STATE.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


import crossref
from store_discover import run_all_discover

if __name__ == "__main__":
    import os

    log("=== Phase 2: cross-reference all product.json files ===")
    crossref.run_crossref(reset_resume=os.environ.get("CROSSREF_RESET") == "1")
    if os.environ.get("SKIP_DISCOVER") == "1":
        log("=== Phase 3 skipped (SKIP_DISCOVER=1; run run_discover.py separately) ===")
    else:
        log("=== Phase 3: discover 500 new products per store ===")
        run_all_discover(500)
    log("=== handoff pipeline complete ===")