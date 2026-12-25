"""Supervise 11-shop harvest until listing_ids>=500 (patch stalls, keep orchestrator up)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from paths import data_file, ensure_layout, log_file  # noqa: E402

SHOPS = (
    "startselect",
    "cdkeys",
    "instant_gaming",
    "mmoga",
    "seagm",
    "offgamers",
    "hrk",
    "difmark",
    "playasia",
    "recharge",
    "nuuvem",
)
CF_HEAVY = frozenset({"startselect", "cdkeys", "seagm", "offgamers", "hrk", "difmark"})
TARGET = 500
LOG = log_file("harvest_supervisor.log")
PROGRESS = log_file("harvest_500_progress.json")
ACTIONS: list[str] = []


def _stats(sid: str) -> tuple[int, int]:
    listing_count = 0
    done_count = 0
    lp = data_file(f"{sid}_listing_ids.json")
    dp = data_file(f"{sid}_done.json")
    if lp.is_file():
        try:
            data = json.loads(lp.read_text(encoding="utf-8"))
            listing_count = len(data) if isinstance(data, dict) else 0
        except Exception:
            pass
    if dp.is_file():
        try:
            data = json.loads(dp.read_text(encoding="utf-8"))
            done_count = len(data) if isinstance(data, (list, set)) else 0
        except Exception:
            pass
    return listing_count, done_count


def snapshot() -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for sid in SHOPS:
        lc, dc = _stats(sid)
        out[sid] = {"listing_ids": lc, "done": dc}
    return out


def write_progress() -> None:
    shops = snapshot()
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS.write_text(
        json.dumps(
            {
                "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "target": TARGET,
                "shops": {
                    sid: {
                        "listing_count": row["listing_ids"],
                        "done_count": row["done"],
                    }
                    for sid, row in shops.items()
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def log_line(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"{ts} {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def harvest_pids() -> list[int]:
    if os.name != "nt":
        return []
    out: list[int] = []
    try:
        for p in subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
                "ForEach-Object { $_.ProcessId.ToString() + '|' + $_.CommandLine }",
            ],
            text=True,
            errors="ignore",
        ).splitlines():
            if "run_harvest_11_until_500" in p:
                pid_s = p.split("|", 1)[0].strip()
                if pid_s.isdigit():
                    out.append(int(pid_s))
    except Exception:
        pass
    return out


def ensure_harvest_running() -> None:
    pids = harvest_pids()
    if len(pids) > 1:
        msg = f"multiple harvest orchestrators {pids}; leaving oldest only"
        log_line(msg)
        ACTIONS.append(f"note: {msg}")
        for pid in sorted(pids)[1:]:
            subprocess.run(
                ["taskkill", "/F", "/PID", str(pid)],
                capture_output=True,
            )
        pids = pids[:1]
    if pids:
        return
    log_line("starting dev/run_harvest_11_until_500.py")
    ACTIONS.append("started run_harvest_11_until_500.py")
    env = os.environ.copy()
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("CHROME_USE_DAEMON", "1")
    env.setdefault("CHROME_ENUM_VIRTUAL_MS", "55000")
    env.setdefault("CHROME_ENUM_TIMEOUT", "180")
    stdout_path = log_file("harvest_500_stdout.log")
    stderr_path = log_file("harvest_500_stderr.log")
    stdout_path.parent.mkdir(parents=True, exist_ok=True)
    out_f = open(stdout_path, "a", encoding="utf-8")
    err_f = open(stderr_path, "a", encoding="utf-8")
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [sys.executable, "-u", str(HERE / "dev" / "run_harvest_11_until_500.py")],
        cwd=str(HERE),
        env=env,
        stdout=out_f,
        stderr=err_f,
        creationflags=flags,
        close_fds=False,
    )


def clear_listing_ids(sid: str) -> None:
    p = data_file(f"{sid}_listing_ids.json")
    if p.is_file():
        p.write_text("{}", encoding="utf-8")
        log_line(f"CLEARED {sid}_listing_ids.json for re-enumerate")
        ACTIONS.append(f"cleared listing_ids {sid}")


def cycle_actions(cur: dict, prev: dict, cycle: int, cf_zero_cycles: dict[str, int]) -> None:
    stalled = [
        sid
        for sid in SHOPS
        if cur[sid]["listing_ids"] < TARGET
        and cur[sid]["listing_ids"] == prev.get(sid, {}).get("listing_ids")
    ]
    if len(stalled) < 2:
        return
    for sid in stalled:
        if cur[sid]["listing_ids"] > 0:
            continue
        if sid in CF_HEAVY:
            cf_zero_cycles[sid] = cf_zero_cycles.get(sid, 0) + 1
            if cf_zero_cycles[sid] >= 3:
                log_line(
                    f"CF note {sid}: still 0 listing_ids after {cf_zero_cycles[sid]} "
                    "unchanged cycles; try CHROME_ENUM_VIRTUAL_MS=70000 + extra seeds"
                )
                ACTIONS.append(f"CF stuck {sid} (0 ids, {cf_zero_cycles[sid]} cycles)")
        if cycle >= 2 and cur[sid]["listing_ids"] == 0 and cf_zero_cycles.get(sid, 0) >= 2:
            clear_listing_ids(sid)
    if cycle >= 2:
        junk_suspects = [
            sid
            for sid in stalled
            if 0 < cur[sid]["listing_ids"] < 30
            and cur[sid]["listing_ids"] == prev.get(sid, {}).get("listing_ids")
        ]
        for sid in junk_suspects:
            log_line(f"stuck low count {sid}={cur[sid]['listing_ids']}; harvest worker should re-enumerate")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--cycles", type=int, default=8)
    parser.add_argument("--interval", type=int, default=180)
    args = parser.parse_args()
    ensure_layout()
    prev = snapshot()
    cf_zero: dict[str, int] = {}
    log_line(f"supervisor start target={TARGET} cycles={args.cycles} interval={args.interval}s")
    write_progress()
    for c in range(1, args.cycles + 1):
        ensure_harvest_running()
        time.sleep(args.interval)
        cur = snapshot()
        write_progress()
        row_bits = [f"{s}:L{cur[s]['listing_ids']}/D{cur[s]['done']}" for s in SHOPS]
        stalled = [
            s
            for s in SHOPS
            if cur[s]["listing_ids"] < TARGET
            and cur[s]["listing_ids"] == prev.get(s, {}).get("listing_ids")
        ]
        log_line(f"cycle {c}/{args.cycles} " + " ".join(row_bits[:5]) + f" … stalled={stalled or 'none'}")
        if len(stalled) >= 2:
            cycle_actions(cur, prev, c, cf_zero)
        prev = cur
        if all(cur[s]["listing_ids"] >= TARGET for s in SHOPS):
            log_line("all shops listing_ids >= target")
            break
    log_line("supervisor end")
    missing = [s for s in SHOPS if _stats(s)[0] < TARGET]
    if missing:
        log_line(f"blockers below {TARGET}: {', '.join(missing)}")


if __name__ == "__main__":
    main()