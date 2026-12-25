"""CLI entry for a single media-enrich worker shard (see dev/media_enrich_supervisor.py)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one media enrich worker shard")
    parser.add_argument("--worker-id", type=int, required=True)
    parser.add_argument("--workers", type=int, default=int(os.environ.get("MEDIA_ENRICH_WORKERS", "3")))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--product-key", default=None)
    args = parser.parse_args()

    cmd = [
        sys.executable,
        "-u",
        str(HERE / "enrich_product_media.py"),
        "--worker-id",
        str(args.worker_id),
        "--workers",
        str(args.workers),
        "--resume",
        "--skip-if-sufficient",
        "--web-search",
    ]
    if args.apply:
        cmd.append("--apply")
    if args.limit is not None:
        cmd.extend(["--limit", str(args.limit)])
    if args.product_key:
        cmd.extend(["--product-key", args.product_key])

    env = os.environ.copy()
    env.setdefault("MEDIA_ENRICH_WEB_SEARCH", "1")
    env.setdefault("MEDIA_SKIP_IF_SUFFICIENT", "1")
    env["MEDIA_ENRICH_WORKER_ID"] = str(args.worker_id)
    raise SystemExit(subprocess.call(cmd, cwd=str(HERE), env=env))


if __name__ == "__main__":
    main()