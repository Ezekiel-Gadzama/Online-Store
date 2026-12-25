"""One harvest worker per active shop; refresh progress; restart stalls (no crossref)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from paths import data_file, ensure_layout, log_file, resolve_products_dir  # noqa: E402

# Harvest now; VPN-skipped shops are not started here.
ACTIVE_SHOPS = (
    "mmoga",
    "startselect",
    "playasia",
    "cdkeys",
    "offgamers",
    "instant_gaming",
    "recharge",
    "seagm",
    "hrk",
    "difmark",
    "nuuvem",
)
CHROME_HEAVY = frozenset({"startselect", "cdkeys", "offgamers", "seagm", "hrk", "difmark"})
ENUM_WHEN_EMPTY = frozenset(ACTIVE_SHOPS)
TARGET = 500
MAX_CHROME = 2
MAX_WORKERS = 7
STALL_SEC = 600
POLL_SEC = 90

LOG = log_file("harvest_per_shop_supervisor.log")
PROGRESS = log_file("harvest_500_progress.json")
HARVEST_LOG_DIR = log_file("per_shop_harvest")


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_line(msg: str) -> None:
    line = f"{_utc()} {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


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
            if isinstance(data, list):
                done_count = len(data)
            elif isinstance(data, set):
                done_count = len(data)
        except Exception:
            pass
    return listing_count, done_count


def write_progress() -> None:
    shops: dict[str, dict[str, int | None]] = {}
    for sid in ACTIVE_SHOPS:
        lc, dc = _stats(sid)
        shops[sid] = {"listing_count": lc, "done_count": dc, "last_error": None}
    PROGRESS.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS.write_text(
        json.dumps(
            {
                "updated_at": _utc(),
                "target": TARGET,
                "supervisor": "harvest_per_shop",
                "shops": shops,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def pending_harvest(lc: int, dc: int) -> bool:
    return lc > 0 and dc < lc


def queue_empty(lc: int, dc: int) -> bool:
    return lc == 0 or (lc > 0 and dc >= lc)


def shop_complete(lc: int, dc: int) -> bool:
    return lc >= TARGET and dc >= lc


def child_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("ONLINE_STORE_PRODUCTS", None)
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("CHROME_USE_DAEMON", "1")
    return env


def ps_command_lines() -> list[tuple[int, str]]:
    if os.name != "nt":
        return []
    try:
        raw = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
                "ForEach-Object { $_.ProcessId.ToString() + '|' + $_.CommandLine }",
            ],
            text=True,
            errors="ignore",
        )
    except Exception:
        return []
    out: list[tuple[int, str]] = []
    for line in raw.splitlines():
        if "|" not in line:
            continue
        pid_s, cmd = line.split("|", 1)
        if pid_s.strip().isdigit():
            out.append((int(pid_s.strip()), cmd))
    return out


def stop_crossref() -> list[int]:
    killed: list[int] = []
    for pid, cmd in ps_command_lines():
        if "run_shop_handoff" in cmd and "--crossref-only" in cmd:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            killed.append(pid)
        elif "product_scraper" in cmd.lower() and "crossref" in cmd.lower() and "--crossref-only" in cmd:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            killed.append(pid)
    if killed:
        log_line(f"stopped crossref pids={killed}")
    else:
        log_line("crossref stop: no --crossref-only process found")
    return killed


def stop_legacy_orchestrators() -> None:
    me = os.getpid()
    for pid, cmd in ps_command_lines():
        if pid == me:
            continue
        if "run_harvest_11_until_500" in cmd or "dev/harvest_supervisor.py" in cmd.replace("\\", "/"):
            subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            log_line(f"stopped legacy orchestrator pid={pid}")


@dataclass
class ShopWorkers:
    harvest: subprocess.Popen | None = None
    enumerate: subprocess.Popen | None = None
    last_done: int = 0
    last_progress_at: float = field(default_factory=time.time)


def _detached_popen(cmd: list[str], log_name: str) -> subprocess.Popen:
    HARVEST_LOG_DIR.mkdir(parents=True, exist_ok=True)
    out_path = HARVEST_LOG_DIR / log_name
    out_f = open(out_path, "a", encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(
        cmd,
        cwd=str(HERE),
        env=child_env(),
        stdout=out_f,
        stderr=subprocess.STDOUT,
        creationflags=flags,
        close_fds=False,
    )


def harvest_cmd(sid: str) -> list[str]:
    return [
        sys.executable,
        "-u",
        str(HERE / "run_shop_handoff.py"),
        "--harvest-only",
        "--site",
        sid,
        "--enumerate-target",
        str(TARGET),
    ]


def enumerate_cmd(sid: str) -> list[str]:
    return [
        sys.executable,
        "-u",
        str(HERE / "run_shop_handoff.py"),
        "--harvest-only",
        "--enumerate-only",
        "--until-target",
        "--site",
        sid,
        "--enumerate-target",
        str(TARGET),
        "--enumerate-attempts",
        "3",
    ]


def running_chrome_count(workers: dict[str, ShopWorkers]) -> int:
    n = 0
    for sid, w in workers.items():
        if w.harvest and w.harvest.poll() is None and sid in CHROME_HEAVY:
            n += 1
        if w.enumerate and w.enumerate.poll() is None and sid in CHROME_HEAVY:
            n += 1
    return n


def running_worker_count(workers: dict[str, ShopWorkers]) -> int:
    n = 0
    for w in workers.values():
        if w.harvest and w.harvest.poll() is None:
            n += 1
        if w.enumerate and w.enumerate.poll() is None:
            n += 1
    return n


def ensure_daemon() -> None:
    import chrome_daemon

    if not chrome_daemon.is_running():
        log_line("starting Chrome daemon (CHROME_USE_DAEMON=1)")
        chrome_daemon.start_daemon()


def reap_and_mark(workers: dict[str, ShopWorkers]) -> None:
    for sid, w in workers.items():
        if w.harvest and w.harvest.poll() is not None:
            code = w.harvest.returncode
            log_line(f"harvest {sid} exited code={code}")
            w.harvest = None
        if w.enumerate and w.enumerate.poll() is not None:
            code = w.enumerate.returncode
            log_line(f"enumerate {sid} exited code={code}")
            w.enumerate = None


def maybe_restart_stall(sid: str, w: ShopWorkers, lc: int, dc: int) -> None:
    if not w.harvest or w.harvest.poll() is not None:
        return
    if not pending_harvest(lc, dc):
        return
    if dc > w.last_done:
        w.last_done = dc
        w.last_progress_at = time.time()
        return
    if time.time() - w.last_progress_at < STALL_SEC:
        return
    log_line(f"stall kill {sid} done stuck at {dc}/{lc} for {STALL_SEC}s")
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(w.harvest.pid)], capture_output=True)
    w.harvest = None
    w.last_progress_at = time.time()


def can_start(sid: str, workers: dict[str, ShopWorkers], *, chrome: bool) -> bool:
    if running_worker_count(workers) >= MAX_WORKERS:
        return False
    if chrome and running_chrome_count(workers) >= MAX_CHROME:
        return False
    return True


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Single poll cycle (for tests)")
    args = parser.parse_args()

    ensure_layout()
    products = resolve_products_dir()
    log_line(
        f"supervisor start shops={','.join(ACTIVE_SHOPS)} "
        f"products={products} CHROME_MAX={MAX_CHROME}"
    )
    stop_crossref()
    stop_legacy_orchestrators()
    write_progress()
    ensure_daemon()

    workers = {sid: ShopWorkers() for sid in ACTIVE_SHOPS}
    for sid in ACTIVE_SHOPS:
        _, dc = _stats(sid)
        workers[sid].last_done = dc

    while True:
        reap_and_mark(workers)
        write_progress()
        bits: list[str] = []

        for sid in ACTIVE_SHOPS:
            lc, dc = _stats(sid)
            w = workers[sid]
            bits.append(f"{sid}:L{lc}/D{dc}")
            maybe_restart_stall(sid, w, lc, dc)

            if shop_complete(lc, dc):
                continue

            chrome = sid in CHROME_HEAVY

            if pending_harvest(lc, dc) and (not w.harvest or w.harvest.poll() is not None):
                if can_start(sid, workers, chrome=chrome):
                    log_line(f"start harvest {sid} pending={lc - dc}")
                    w.harvest = _detached_popen(harvest_cmd(sid), f"{sid}_harvest.log")
                    w.last_done = dc
                    w.last_progress_at = time.time()
            elif (
                sid in ENUM_WHEN_EMPTY
                and queue_empty(lc, dc)
                and lc < TARGET
                and (not w.enumerate or w.enumerate.poll() is not None)
                and (not w.harvest or w.harvest.poll() is not None)
            ):
                if can_start(sid, workers, chrome=chrome):
                    log_line(f"start enumerate {sid} (empty queue, listing={lc})")
                    w.enumerate = _detached_popen(enumerate_cmd(sid), f"{sid}_enum.log")

        log_line("tick " + " ".join(bits))
        if args.once:
            break
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()