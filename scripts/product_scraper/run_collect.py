"""One entrypoint for catalog collection with shared filters (see collect/filters.py).

  python run_collect.py discover 200 --kind physical --sites ozon,wildberries --brand Nike --min-price-rub 1000
  python run_collect.py discover 100 --kind digital --sites steam,eneba --brand "Elden" --min-price-usd 5
  python run_collect.py harvest --source eneba --brand Adobe
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from collect.cli import add_filter_arguments, filters_from_args
from discover.runner import DiscoverRunner
from harvest.runner import HarvestRunner
from sources.registry import get_source, list_sources


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect products from configured web sources")
    add_filter_arguments(parser)
    sub = parser.add_subparsers(dest="mode", required=True)

    h = sub.add_parser("harvest", help="Bulk download from a harvest role (e.g. eneba)")
    h.add_argument("--source", action="append", dest="sources")
    h.add_argument("--all", action="store_true")
    h.add_argument("--enumerate-target", type=int, default=None)

    d = sub.add_parser("discover", help="Scrape new listings into product.json")
    d.add_argument("limit", type=int, nargs="?", default=500)
    d.add_argument("site_id", nargs="?", default=None)
    d.add_argument("--intl-only", action="store_true")

    args = parser.parse_args()
    filters = filters_from_args(args)

    if args.mode == "harvest":
        if args.sources:
            runners = [HarvestRunner(get_source(s)) for s in args.sources]
        elif args.all:
            runners = [HarvestRunner(s) for s in list_sources()]
        else:
            runners = [HarvestRunner(s) for s in list_sources()]
        for r in runners:
            r.run(enumerate_target=args.enumerate_target, filters=filters)
    elif args.mode == "discover":
        runner = DiscoverRunner()
        if args.site_id:
            runner.run_site(args.site_id, args.limit, filters=filters)
        else:
            runner.run_all(args.limit, include_ru=not args.intl_only, filters=filters)


if __name__ == "__main__":
    main()