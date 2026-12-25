"""Spawn N media-enrich worker shards (catalog partition by unique_key hash)."""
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

from paths import ensure_layout, log_file, resolve_products_dir  # noqa: E402

WORKERS = int(os.environ.get("MEDIA_ENRICH_WORKERS", "3"))
LOG = log_file("media_enrich_supervisor.log")
WORKER_LOG_DIR = log_file("per_worker_media_enrich")
POLL_SEC = int(os.environ.get("MEDIA_ENRICH_POLL_SEC", "120"))


def _utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_line(msg: str) -> None:
    line = f"{_utc()} {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def child_env(worker_id: int) -> dict[str, str]:
    env = os.environ.copy()
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("MEDIA_ENRICH_WEB_SEARCH", "1")
    env.setdefault("MEDIA_SKIP_IF_SUFFICIENT", "1")
    env["MEDIA_ENRICH_WORKER_ID"] = str(worker_id)
    # Share harvest Chrome daemon when already running; worker priority lowered inside enrich script.
    env.setdefault("CHROME_USE_DAEMON", "1")
    env.pop("ONLINE_STORE_PRODUCTS", None)
    return env


def worker_cmd(worker_id: int) -> list[str]:
    return [
        sys.executable,
        "-u",
        str(HERE / "enrich_product_media.py"),
        "--apply",
        "--resume",
        "--skip-if-sufficient",
        "--web-search",
        "--worker-id",
        str(worker_id),
        "--workers",
        str(WORKERS),
    ]


def detached_popen(cmd: list[str], log_name: str, worker_id: int) -> subprocess.Popen:
    WORKER_LOG_DIR.mkdir(parents=True, exist_ok=True)
    out_path = WORKER_LOG_DIR / log_name
    out_f = open(out_path, "a", encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(
        cmd,
        cwd=str(HERE),
        env=child_env(worker_id),
        stdout=out_f,
        stderr=subprocess.STDOUT,
        creationflags=flags,
        close_fds=False,
    )


def worker_alive(proc: subprocess.Popen | None) -> bool:
    return proc is not None and proc.poll() is None


def write_status(procs: dict[int, subprocess.Popen]) -> None:
    status_path = log_file("media_enrich_workers.json")
    rows = {
        str(wid): {"pid": p.pid, "alive": worker_alive(p)}
        for wid, p in procs.items()
    }
    status_path.write_text(
        json.dumps({"updated_at": _utc(), "workers": WORKERS, "pids": rows}, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Media enrich worker supervisor")
    parser.add_argument(
        "--spawn-only",
        action="store_true",
        help="Start detached workers and exit (for Cursor/CI; no restart loop)",
    )
    args = parser.parse_args()

    ensure_layout()
    products = resolve_products_dir()
    log_line(f"supervisor start workers={WORKERS} products={products}")
    procs: dict[int, subprocess.Popen] = {}
    for wid in range(WORKERS):
        procs[wid] = detached_popen(worker_cmd(wid), f"worker_{wid}.log", wid)
        log_line(f"started worker={wid} pid={procs[wid].pid}")
    write_status(procs)

    if args.spawn_only:
        log_line("spawn-only: exiting; workers stay detached")
        return

    try:
        while True:
            time.sleep(POLL_SEC)
            for wid, proc in list(procs.items()):
                if worker_alive(proc):
                    continue
                code = proc.poll()
                log_line(f"worker={wid} exited code={code}; restarting")
                procs[wid] = detached_popen(worker_cmd(wid), f"worker_{wid}.log", wid)
                log_line(f"restarted worker={wid} pid={procs[wid].pid}")
            write_status(procs)
    except KeyboardInterrupt:
        log_line("supervisor interrupted; workers keep running detached")


if __name__ == "__main__":
    main()