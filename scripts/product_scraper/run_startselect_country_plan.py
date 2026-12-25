"""Execute startselect_country_keys plan phases (see .cursor/plans).

  python run_startselect_country_plan.py --phase reprofile --apply
  python run_startselect_country_plan.py --phase harvest
  python run_startselect_country_plan.py --phase crossref-full
  python run_startselect_country_plan.py --phase report
  python run_startselect_country_plan.py --all   # long; harvest + full crossref last
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE / "state" / "logs" / "startselect_plan.log"

NEW_SHOPS = (
    "startselect", "cdkeys", "instant_gaming", "mmoga", "seagm", "offgamers",
    "hrk", "difmark", "playasia", "recharge", "nuuvem",
)


def log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _py(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=HERE, check=False)


def phase_reprofile(apply: bool, move_folders: bool, limit: int | None) -> None:
    log("=== Phase 1: region re-profile (existing catalog) ===")
    cmd = [str(HERE / "reprofile_regions.py")]
    if apply:
        cmd.append("--apply")
    if move_folders:
        cmd.append("--move-folders")
    if limit:
        cmd.extend(["--limit", str(limit)])
    subprocess.run(cmd, cwd=HERE, check=False)


def phase_harvest(target: int, skip_daemon: bool) -> None:
    log(f"=== Phase 4: harvest 500×11 shops (target={target}) ===")
    if not skip_daemon:
        os.environ.setdefault("CHROME_USE_DAEMON", "1")
        import chrome_daemon

        if not chrome_daemon.is_running():
            log("starting chrome daemon…")
            chrome_daemon.start_daemon()
    from harvest.runner import HarvestRunner
    from sources.registry import get_source

    for sid in NEW_SHOPS:
        log(f"harvest {sid}")
        try:
            HarvestRunner(get_source(sid)).run(enumerate_target=target)
        except Exception as e:
            log(f"FAIL {sid}: {e!r}")


def phase_crossref_full(reset: bool) -> None:
    log("=== Phase 5: full crossref (all product.json) ===")
    os.environ["CROSSREF_RESUME_FILE"] = "crossref_resume_full.json"
    if reset:
        os.environ["CROSSREF_RESET"] = "1"
    import crossref

    crossref.run_crossref(reset_resume=reset)


def phase_report() -> None:
    log("=== Phase 6: Spotify / Netflix country report ===")
    _py(str(HERE / "run_country_report.py"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Startselect + region plan phases")
    parser.add_argument(
        "--phase",
        choices=("reprofile", "harvest", "crossref-full", "report"),
        action="append",
        dest="phases",
    )
    parser.add_argument("--all", action="store_true", help="reprofile(apply) + harvest + crossref-full + report")
    parser.add_argument("--apply", action="store_true", help="reprofile: write JSON")
    parser.add_argument("--move-folders", action="store_true")
    parser.add_argument("--reprofile-limit", type=int, default=None)
    parser.add_argument("--enumerate-target", type=int, default=500)
    parser.add_argument("--crossref-reset", action="store_true", help="reset crossref_resume_full.json")
    parser.add_argument("--skip-daemon", action="store_true")
    args = parser.parse_args()

    phases = args.phases or []
    if args.all:
        phases = ["reprofile", "harvest", "crossref-full", "report"]
        args.apply = True

    if not phases:
        parser.error("Pass --phase … or --all")

    for ph in phases:
        if ph == "reprofile":
            phase_reprofile(args.apply, args.move_folders, args.reprofile_limit)
        elif ph == "harvest":
            phase_harvest(args.enumerate_target, args.skip_daemon)
        elif ph == "crossref-full":
            phase_crossref_full(args.crossref_reset)
        elif ph == "report":
            phase_report()
    log("plan phases done")


if __name__ == "__main__":
    main()