"""Snapshot disk paths while crossref runs. Logs deltas to state/logs/crossref_disk_monitor.log"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
LOG = HERE / "state" / "logs" / "crossref_disk_monitor.log"
TEMP = Path(os.environ.get("LOCALAPPDATA", "")) / "Temp"
DOCKER = Path(os.environ.get("LOCALAPPDATA", "")) / "Docker"

WATCH = {
    "products": REPO / "products",
    "product_scraper_state": HERE / "state",
    "online_store_repo": REPO,
    "localappdata_docker": DOCKER,
}


def _dir_bytes(path: Path) -> int:
    if not path.is_dir():
        return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            p = Path(root) / name
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def _chrome_h_temp() -> tuple[int, int]:
    if not TEMP.is_dir():
        return 0, 0
    n = 0
    total = 0
    for p in TEMP.iterdir():
        if p.is_dir() and p.name.startswith("chrome_h_"):
            n += 1
            total += _dir_bytes(p)
    return n, total


def snapshot() -> dict:
    out = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    for key, path in WATCH.items():
        out[key] = {"path": str(path), "bytes": _dir_bytes(path) if path.exists() else 0}
    cnt, tb = _chrome_h_temp()
    out["chrome_h_temp"] = {"count": cnt, "bytes": tb, "parent": str(TEMP)}
    return out


def _fmt(b: int) -> str:
    if b >= 1 << 30:
        return f"{b / (1 << 30):.2f} GB"
    if b >= 1 << 20:
        return f"{b / (1 << 20):.1f} MB"
    if b >= 1 << 10:
        return f"{b / (1 << 10):.1f} KB"
    return f"{b} B"


def main():
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--interval", type=int, default=90, help="seconds between samples")
    ap.add_argument("--rounds", type=int, default=8, help="number of samples (incl. first)")
    args = ap.parse_args()

    LOG.parent.mkdir(parents=True, exist_ok=True)
    prev = snapshot()
    line = f"START {json.dumps(prev, ensure_ascii=False)}\n"
    print(line.strip())
    LOG.write_text(LOG.read_text(encoding="utf-8") + line if LOG.exists() else line, encoding="utf-8")

    for i in range(1, args.rounds):
        time.sleep(args.interval)
        cur = snapshot()
        deltas = {}
        for k in set(prev) - {"at"}:
            if k not in cur:
                continue
            if isinstance(prev[k], dict) and "bytes" in prev[k]:
                deltas[k] = cur[k]["bytes"] - prev[k]["bytes"]
            elif k == "chrome_h_temp":
                deltas[k] = cur[k]["bytes"] - prev[k]["bytes"]
        worst = max(deltas.items(), key=lambda x: x[1]) if deltas else ("", 0)
        msg = (
            f"[{cur['at']}] round {i}/{args.rounds - 1} | "
            f"chrome_h_* {cur['chrome_h_temp']['count']} dirs {_fmt(cur['chrome_h_temp']['bytes'])} | "
            f"products {_fmt(cur['products']['bytes'])} (Δ {_fmt(deltas.get('products', 0))}) | "
            f"largest Δ {worst[0]} {_fmt(worst[1])}"
        )
        print(msg, flush=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
        prev = cur

    print(f"Log: {LOG}")


if __name__ == "__main__":
    main()