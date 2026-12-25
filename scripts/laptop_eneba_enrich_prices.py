"""Laptop batch: enrich media + probe Eneba checkout totals into product.json (no Yandex API).

Media: Bing/Steam/Eneba gallery via enrich_product_media.py filters.
Prices: supply Playwright (headed Chrome CDP :9333). Card payment tab/radio only — totals include
service fee; no PAN/CVV/expiry/name and no submit (``SUPPLY_STOP_BEFORE_PAY=1`` set at runtime).

Log: repo ``_tmp/laptop_enrich_prices.log``
Resume: ``scripts/product_scraper/state/data/laptop_eneba_enrich_resume.json``

Example (venv from AGENTS.md, catalog on D:):

  # Default catalog: <repo>/products (paths.py). Optional override:
  # $env:ONLINE_STORE_PRODUCTS = '<repo>\\products'
  $env:SUPPLY_BROWSER_HEADED = '1'
  $env:SUPPLY_BROWSER_KEEP_OPEN = '1'
  $env:FULFILLMENT_PAYMENT_METHOD = 'card'
  $env:SUPPLY_STOP_BEFORE_PAY = '1'
  $env:SUPPLY_WALLET_ONLY = '0'
  $env:SUPPLY_MAX_COST_RATIO = '0'
  $env:FULFILLMENT_PAYMENT_METHOD = 'card'
  $env:SUPPLY_WALLET_ONLY = '0'
  & 'C:\\Users\\ezeki\\AppData\\Local\\Temp\\os-supply-py\\Scripts\\python.exe' `
    scripts/laptop_eneba_enrich_prices.py --apply --limit 30

Media-only or prices-only: ``--media-only`` / ``--prices-only``.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRAPER = REPO / "scripts" / "product_scraper"
LOG_PATH = REPO / "_tmp" / "laptop_enrich_prices.log"
RESUME_PATH = SCRAPER / "state" / "data" / "laptop_eneba_enrich_resume.json"

sys.path.insert(0, str(SCRAPER))
sys.path.insert(0, str(REPO / "backend"))

from catalog_fields import (  # noqa: E402
    apply_eneba_checkout_pricing,
    eneba_listing_url,
    has_eneba_link,
)
from enrich_product_media import enrich_one, media_quota_met  # noqa: E402
from paths import DATA_DIR, ensure_layout, iter_product_json_files  # noqa: E402
from app.services.yandex_catalog_rules import SELLING_PRICE_MARKUP  # noqa: E402
from app.supply.buyers.shops import EnebaBuyer  # noqa: E402


def _ensure_eneba_price_probe_env() -> None:
    os.environ.setdefault("SUPPLY_STOP_BEFORE_PAY", "1")
    os.environ.setdefault("FULFILLMENT_PAYMENT_METHOD", "card")
    os.environ.setdefault("SUPPLY_WALLET_ONLY", "0")


def _log(msg: str) -> None:
    line = f"{datetime.datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _load_resume() -> dict:
    if RESUME_PATH.is_file():
        try:
            return json.loads(RESUME_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"done_keys": [], "media_done": [], "price_done": []}


def _save_resume(state: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RESUME_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _candidates(*, need_price: bool) -> list[tuple[Path, dict, str]]:
    rows: list[tuple[Path, dict, str, int, int]] = []
    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not has_eneba_link(doc):
            continue
        url = eneba_listing_url(doc)
        if not url:
            continue
        product_dir = pf.parent
        missing_media = 0 if media_quota_met(product_dir, doc) else 1
        missing_price = 1
        if doc.get("eneba_checkout_total_rub"):
            missing_price = 0
        elif not need_price:
            missing_price = 0
        rows.append((pf, doc, url, missing_media, missing_price))
    rows.sort(key=lambda r: (-r[3], -r[4], (r[1].get("unique_key") or str(r[0]))))
    return [(pf, doc, url) for pf, doc, url, _, _ in rows]


def _run_media_batch(limit: int, *, apply: bool, resume: bool, web_search: bool) -> None:
    env = {**os.environ}
    env.setdefault("ONLINE_STORE_PRODUCTS", os.environ.get("ONLINE_STORE_PRODUCTS", ""))
    cmd = [
        sys.executable,
        str(SCRAPER / "enrich_product_media.py"),
        "--eneba-only",
        "--missing-media-first",
        "--skip-if-sufficient",
    ]
    if web_search:
        cmd.append("--web-search")
    if resume:
        cmd.append("--resume")
    if apply:
        cmd.append("--apply")
    if limit:
        cmd.extend(["--limit", str(limit)])
    _log(f"media subprocess: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=str(SCRAPER), env=env, check=False)


def _probe_checkout(
    product_dir: Path,
    doc: dict,
    url: str,
    *,
    apply: bool,
) -> tuple[bool, str]:
    buyer = EnebaBuyer()
    pa = doc.get("purchasable_amount")
    if not isinstance(pa, dict):
        pa = None
    result = buyer.purchase(url, quantity=1, purchasable_amount=pa, selling_price_rub=None)
    detail = (result.detail or "").strip()
    total = (result.extra or {}).get("checkout_total_rub")
    if total is not None and float(total) > 0:
        before = apply_eneba_checkout_pricing(doc, float(total), markup=SELLING_PRICE_MARKUP)
        key = doc.get("unique_key") or str(product_dir)
        _log(
            f"price ok key={key} url={url[:80]} cost_rub={doc['eneba_checkout_total_rub']} "
            f"sell_rub={doc['yandex_selling_price_rub']} before={before}"
        )
        if apply:
            (product_dir / "product.json").write_text(
                json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return True, detail or "ok"
    _log(f"price miss key={doc.get('unique_key')} detail={detail} status={result.status}")
    return False, detail or result.status


def main() -> None:
    parser = argparse.ArgumentParser(description="Laptop Eneba media + checkout price batch")
    parser.add_argument("--apply", action="store_true", help="Write product.json and media files")
    parser.add_argument("--limit", type=int, default=30, help="Max products per phase (default 30)")
    parser.add_argument("--resume", action="store_true", help="Skip keys in laptop_eneba_enrich_resume.json")
    parser.add_argument("--media-only", action="store_true")
    parser.add_argument("--prices-only", action="store_true")
    parser.add_argument("--inline-media", action="store_true", help="Call enrich_one in-process (no subprocess)")
    parser.add_argument("--no-web-search", action="store_true", help="Skip --web-search for media subprocess")
    parser.add_argument("--subprocess-media", action="store_true", help="Force enrich_product_media.py subprocess")
    args = parser.parse_args()
    _ensure_eneba_price_probe_env()
    ensure_layout()
    do_media = not args.prices_only
    do_prices = not args.media_only
    state = _load_resume() if args.resume else {"done_keys": [], "media_done": [], "price_done": []}
    done_media = set(state.get("media_done") or [])
    done_price = set(state.get("price_done") or [])

    products_root = os.environ.get("ONLINE_STORE_PRODUCTS", "(default from paths.py)")
    _log(
        f"start apply={args.apply} limit={args.limit} media={do_media} prices={do_prices} "
        f"products={products_root}"
    )

    if do_media:
        use_subprocess = args.subprocess_media or not args.inline_media
        if use_subprocess:
            _run_media_batch(
                args.limit,
                apply=args.apply,
                resume=args.resume,
                web_search=not args.no_web_search,
            )
        else:
            n = 0
            for pf in iter_product_json_files():
                if args.limit and n >= args.limit:
                    break
                try:
                    doc = json.loads(pf.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if not has_eneba_link(doc):
                    continue
                key = doc.get("unique_key") or str(pf)
                if args.resume and key in done_media:
                    continue
                if media_quota_met(pf.parent, doc):
                    continue
                n += 1
                stats = enrich_one(
                    pf.parent,
                    doc,
                    dry_run=not args.apply,
                    skip_if_exists=False,
                    skip_if_sufficient=True,
                    web_search=not args.no_web_search,
                )
                _log(f"media inline key={key} stats={stats}")
                if args.apply and args.resume:
                    done_media.add(key)
                    state["media_done"] = sorted(done_media)
                    _save_resume(state)

    if do_prices:
        rows = _candidates(need_price=True)
        n = 0
        for pf, doc, url in rows:
            if args.limit and n >= args.limit:
                break
            key = doc.get("unique_key") or str(pf)
            if args.resume and key in done_price:
                continue
            if doc.get("eneba_checkout_total_rub") and args.resume:
                done_price.add(key)
                continue
            n += 1
            ok, detail = _probe_checkout(pf.parent, doc, url, apply=args.apply)
            if args.resume:
                done_price.add(key)
                state["price_done"] = sorted(done_price)
                _save_resume(state)
            if not ok and "dry_run_eneba_total_captured" not in detail:
                _log(f"price phase warning key={key} ({detail})")

    _log("finished")


if __name__ == "__main__":
    main()