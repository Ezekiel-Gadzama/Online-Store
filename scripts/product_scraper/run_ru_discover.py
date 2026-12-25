"""Yandex / Ozon / WB discovery only — shelf (discounted) RUB prices."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from paths import ensure_layout, log_file

ensure_layout()
LOG = log_file("ru_discover.log")
STATE = LOG.parent


def log(msg):
    STATE.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


if __name__ == "__main__":
    def _lim(i, default):
        if len(sys.argv) > i:
            return int(sys.argv[i])
        return int(default)

    yandex = int(os.environ.get("RU_YANDEX_LIMIT", _lim(1, "500")))
    ozon = int(os.environ.get("RU_OZON_LIMIT", _lim(2, "500")))
    wb = int(os.environ.get("RU_WB_LIMIT", _lim(3, "500")))
    from ru_market_discover import run_ru_markets

    log(f"=== RU discover yandex={yandex} ozon={ozon} wb={wb} (display/sale prices) ===")
    totals = run_ru_markets(yandex=yandex, ozon=ozon, wb=wb)
    log(f"=== done totals={json.dumps(totals, ensure_ascii=False)} ===")