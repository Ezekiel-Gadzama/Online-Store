"""Subscriptions + RU marketplaces — run parallel to cross-ref (no proxy for RU)."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from paths import ensure_layout, log_file

ensure_layout()
LOG_PATH = log_file("extended_discover.log")
STATE = LOG_PATH.parent


def log(msg):
    STATE.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


if __name__ == "__main__":
    brand_limit = 1000
    ru_each = 500
    args = sys.argv[1:]
    if args and args[0].isdigit():
        brand_limit = int(args[0])
        args = args[1:]
    if len(args) >= 3:
        ru_each = int(args[0])
        args = args[1:]

    from subscription_discover import discover_brands
    from ru_market_discover import run_ru_markets

    log(f"=== extended discover brands limit={brand_limit} ===")
    n_brand = discover_brands(brand_limit)
    log(f"=== brands added {n_brand} ===")

    log(f"=== RU markets {ru_each} each (RU_HEADLESS_PROXY direct default) ===")
    totals = run_ru_markets(yandex=ru_each, ozon=ru_each, wb=ru_each)
    log(f"=== RU complete totals={json.dumps(totals)} ===")