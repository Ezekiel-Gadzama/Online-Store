"""Discover (scrape) new catalog items from configured sites → product.json.

  python run_discover.py 500              # all discover + discover_ru sites
  python run_discover.py 500 ozon         # one site id from config/sites.json
  python run_discover.py 500 --intl-only  # skip Yandex/Ozon/WB
  python run_discover.py 200 ozon --kind physical --brand Nike --min-price-rub 500 --query "кроссовки"
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from collect.cli import add_filter_arguments, filters_from_args
from paths import ensure_layout, log_file
from discover.runner import DiscoverRunner
from sources.site_registry import discover_label, get_site, load_sites, sites_with_role

ensure_layout()
LOG_PATH = log_file("discover_run.log")
STATE = LOG_PATH.parent


def log(msg: str) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape new products into the catalog")
    parser.add_argument("limit", nargs="?", type=int, default=500)
    parser.add_argument("site_id", nargs="?", help="Site id from sites.json (e.g. ozon, steam)")
    parser.add_argument("--intl-only", action="store_true", help="Skip RU marketplaces")
    add_filter_arguments(parser)
    args = parser.parse_args()
    filters = filters_from_args(args)

    runner = DiscoverRunner()
    if args.site_id:
        row = get_site(args.site_id)
        if not row:
            for r in load_sites():
                if discover_label(r).lower() == args.site_id.lower():
                    row = r
                    break
            if not row:
                ids = [str(s.get("id")) for s in load_sites()]
                raise SystemExit(f"Unknown site {args.site_id!r}. ids: {', '.join(ids)}")
        sid = str(row["id"])
        log(f"=== discover {sid} limit={args.limit} ===")
        n = runner.run_site(sid, args.limit, filters=filters)
        log(f"=== discover {sid} added {n} ===")
    else:
        log(f"=== discover all enabled sites limit={args.limit} | {filters.summary()} ===")
        totals = runner.run_all(args.limit, include_ru=not args.intl_only, filters=filters)
        log(f"=== discover complete totals={totals} ===")


if __name__ == "__main__":
    main()