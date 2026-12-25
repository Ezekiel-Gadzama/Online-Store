"""Start/stop the reusable headless Chrome used by crossref and shop harvest."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import chrome_daemon


def main() -> None:
    p = argparse.ArgumentParser(description="Background Chrome for product_scraper")
    p.add_argument("action", choices=("start", "stop", "status", "test", "purge"))
    p.add_argument("--port", type=int, default=chrome_daemon.DEFAULT_PORT)
    p.add_argument("--purge", action="store_true",
                   help="with 'stop': delete the Chrome profile dir after stopping")
    args = p.parse_args()
    if args.action == "start":
        ok = chrome_daemon.start_daemon(port=args.port)
        raise SystemExit(0 if ok else 1)
    if args.action == "stop":
        chrome_daemon.stop_daemon(port=args.port, purge=args.purge)
        return
    if args.action == "purge":
        chrome_daemon.stop_daemon(port=args.port, purge=True)
        return
    if args.action == "status":
        print("running" if chrome_daemon.is_running(args.port) else "stopped")
        return
    if args.action == "test":
        chrome_daemon.start_daemon(port=args.port)
        html = chrome_daemon.daemon_fetch("https://example.com", virtual_time_ms=3000, timeout=25)
        print("len", len(html), "ok", "Example Domain" in html)


if __name__ == "__main__":
    main()