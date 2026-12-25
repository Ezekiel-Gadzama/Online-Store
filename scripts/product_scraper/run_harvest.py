"""Harvest catalog items from configured site sources.

  python run_harvest.py              # default enabled source(s)
  python run_harvest.py --source eneba
  python run_harvest.py --all          # every enabled source in config/sites.json
"""
import argparse
import io
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from collect.cli import add_filter_arguments, filters_from_args
from harvest.runner import HarvestRunner
from sources.registry import get_source, list_sources


def main() -> None:
    parser = argparse.ArgumentParser(description="Download products from web sources")
    add_filter_arguments(parser)
    parser.add_argument(
        "--source",
        action="append",
        dest="sources",
        metavar="ID",
        help="Source id (repeatable). Default: enabled sources from config.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Run every enabled source in sites.json",
    )
    parser.add_argument(
        "--new-shops",
        action="store_true",
        help="Harvest all 11 new shops (Startselect + 10) from sites.json",
    )
    parser.add_argument(
        "--enumerate-target",
        type=int,
        default=None,
        help="Max listing ids to collect when cache file is missing",
    )
    args = parser.parse_args()
    filters = filters_from_args(args)

    new_shop_ids = (
        "startselect", "cdkeys", "instant_gaming", "mmoga", "seagm", "offgamers",
        "hrk", "difmark", "playasia", "recharge", "nuuvem",
    )
    if args.sources:
        runners = [HarvestRunner(get_source(s)) for s in args.sources]
    elif args.new_shops:
        runners = [HarvestRunner(get_source(s)) for s in new_shop_ids]
    elif args.all:
        runners = [HarvestRunner(s) for s in list_sources()]
    else:
        runners = [HarvestRunner(s) for s in list_sources(role="harvest")]

    for runner in runners:
        runner.run(enumerate_target=args.enumerate_target, filters=filters)


if __name__ == "__main__":
    main()