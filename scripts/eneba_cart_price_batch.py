"""Fast batch: Eneba cart totals → product.json (laptop CDP Chrome :9333, no payment).

Card payment radio/tab only (``FULFILLMENT_PAYMENT_METHOD=card``); total incl. service fee; never
fill PAN/CVV/expiry/name or submit. Sets ``SUPPLY_STOP_BEFORE_PAY=1`` at startup unless already set.

Log: repo ``_tmp/eneba_cart_prices.log``
Resume: ``scripts/product_scraper/state/data/eneba_cart_price_resume.json``

Example::

  # Default catalog: <repo>/products (paths.py). Optional override:
  # $env:ONLINE_STORE_PRODUCTS = '<repo>\\products'
  $env:SUPPLY_BROWSER_HEADED = '1'
  $env:SUPPLY_BROWSER_KEEP_OPEN = '1'
  $env:SUPPLY_STOP_BEFORE_PAY = '1'
  $env:SUPPLY_MAX_COST_RATIO = '0'
  $env:FULFILLMENT_PAYMENT_METHOD = 'card'
  $env:SUPPLY_WALLET_ONLY = '0'
  python scripts/eneba_cart_price_batch.py --apply --limit 5 --resume
  python scripts/eneba_cart_price_batch.py --apply --all --resume
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRAPER = REPO / "scripts" / "product_scraper"
LOG_PATH = REPO / "_tmp" / "eneba_cart_prices.log"
RESUME_PATH = SCRAPER / "state" / "data" / "eneba_cart_price_resume.json"

sys.path.insert(0, str(SCRAPER))
sys.path.insert(0, str(REPO / "backend"))

from catalog_fields import apply_eneba_checkout_pricing, eneba_listing_url, has_eneba_link  # noqa: E402
from paths import DATA_DIR, ensure_layout, iter_product_json_files  # noqa: E402
from app.services.yandex_catalog_rules import SELLING_PRICE_MARKUP  # noqa: E402
from app.supply.buyers.playwright_flow import probe_eneba_cart_price, run_eneba_cart_price_batch  # noqa: E402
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
    return {"ok_keys": [], "errors": {}}


def _save_resume(state: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    RESUME_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _already_probed(doc: dict, *, resume: bool, ok_keys: set[str], key: str) -> bool:
    if resume and key in ok_keys:
        return True
    if resume and doc.get("price_basis") == "eneba_cart_probe" and doc.get("eneba_checkout_total_rub"):
        return True
    return False


def _collect_rows() -> list[tuple[Path, dict, str]]:
    rows: list[tuple[Path, dict, str]] = []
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
        rows.append((pf, doc, url))
    rows.sort(key=lambda r: (r[1].get("unique_key") or str(r[0])))
    return rows


def _apply_pricing(doc: dict, total_rub: float) -> None:
    apply_eneba_checkout_pricing(doc, float(total_rub), markup=SELLING_PRICE_MARKUP)
    doc["price_basis"] = "eneba_cart_probe"


def _run_batch_inline(
    work: list[tuple[Path, dict, str, str]],
    *,
    apply: bool,
    resume: bool,
    state: dict,
) -> None:
    ok_keys = set(state.get("ok_keys") or [])
    errors: dict = dict(state.get("errors") or {})
    payload = []
    meta: list[tuple[Path, dict, str, str]] = []
    for pf, doc, url, key in work:
        pa = doc.get("purchasable_amount")
        if not isinstance(pa, dict):
            pa = None
        payload.append((url, pa))
        meta.append((pf, doc, url, key))

    results = run_eneba_cart_price_batch(payload, quantity=1)
    for (pf, doc, url, key), (_, result) in zip(meta, results, strict=True):
        detail = (result.detail or "").strip()
        total = (result.extra or {}).get("checkout_total_rub")
        breakdown = (result.extra or {}).get("cart_breakdown")
        if total is not None and float(total) > 0:
            _apply_pricing(doc, float(total))
            _log(
                f"ok key={key} total_rub={doc['eneba_checkout_total_rub']} "
                f"sell={doc.get('yandex_selling_price_rub')} breakdown={breakdown}"
            )
            if apply:
                (pf.parent / "product.json").write_text(
                    json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            if resume:
                ok_keys.add(key)
                errors.pop(key, None)
                state["ok_keys"] = sorted(ok_keys)
                state["errors"] = errors
                _save_resume(state)
            continue
        err = detail or result.status
        _log(f"miss key={key} detail={err} url={url[:90]}")
        if resume:
            errors[key] = err
            state["errors"] = errors
            _save_resume(state)


def _run_sequential(
    work: list[tuple[Path, dict, str, str]],
    *,
    apply: bool,
    resume: bool,
    state: dict,
) -> None:
    """Fallback: one Playwright session, probe helper per row (same as batch API)."""
    from playwright.sync_api import sync_playwright

    from app.supply.buyers.playwright_flow import (
        _checkout_page,
        _eneba_probe_begin_clear,
        _keep_browser_open,
        _launch_chromium,
        _proxy_attempts,
        _resolve_eneba_page,
    )
    from app.supply.store_checkout_lock import release_store_checkout, try_acquire_store_checkout

    ok_keys = set(state.get("ok_keys") or [])
    errors: dict = dict(state.get("errors") or {})
    buyer = EnebaBuyer()
    if not try_acquire_store_checkout("eneba"):
        _log("abort store_busy eneba")
        return
    try:
        with sync_playwright() as pw:
            browser = None
            page = None
            seed_url = work[0][2] if work else ""
            for proxy_idx, attempt_proxy in enumerate(_proxy_attempts()):
                if browser is not None and not _keep_browser_open():
                    browser.close()
                browser = _launch_chromium(pw, attempt_proxy)
                page = _checkout_page(browser)
                page = _resolve_eneba_page(page)
                if page is not None:
                    if proxy_idx:
                        _log("proxy retry; clearing eneba cart before probes")
                    _eneba_probe_begin_clear(page, buyer, seed_url, 1)
                    break
            if page is None:
                _log("abort browser_not_started")
                return
            for pf, doc, url, key in work:
                pa = doc.get("purchasable_amount")
                if not isinstance(pa, dict):
                    pa = None
                result = probe_eneba_cart_price(page, buyer, url, quantity=1, purchasable_amount=pa)
                detail = (result.detail or "").strip()
                total = (result.extra or {}).get("checkout_total_rub")
                breakdown = (result.extra or {}).get("cart_breakdown")
                if total is not None and float(total) > 0:
                    _apply_pricing(doc, float(total))
                    _log(
                        f"ok key={key} total_rub={doc['eneba_checkout_total_rub']} "
                        f"sell={doc.get('yandex_selling_price_rub')} breakdown={breakdown}"
                    )
                    if apply:
                        (pf.parent / "product.json").write_text(
                            json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
                        )
                    if resume:
                        ok_keys.add(key)
                        errors.pop(key, None)
                        state["ok_keys"] = sorted(ok_keys)
                        state["errors"] = errors
                        _save_resume(state)
                    continue
                err = detail or result.status
                _log(f"miss key={key} detail={err} url={url[:90]}")
                if resume:
                    errors[key] = err
                    state["errors"] = errors
                    _save_resume(state)
            if browser is not None and not _keep_browser_open():
                browser.close()
    finally:
        release_store_checkout("eneba")


def main() -> None:
    parser = argparse.ArgumentParser(description="Eneba cart price batch (laptop CDP, no pay)")
    parser.add_argument("--apply", action="store_true", help="Write product.json")
    parser.add_argument("--limit", type=int, default=0, help="Max products (0 unless --all)")
    parser.add_argument("--all", action="store_true", help="Process all eneba-linked products")
    parser.add_argument("--resume", action="store_true", help="Skip keys already probed OK")
    parser.add_argument(
        "--sequential-lock",
        action="store_true",
        help="Internal: single-session loop without batch semaphore wrapper",
    )
    args = parser.parse_args()
    _ensure_eneba_price_probe_env()
    ensure_layout()
    state = _load_resume() if args.resume else {"ok_keys": [], "errors": {}}
    ok_keys = set(state.get("ok_keys") or [])

    limit = 0 if args.all else (args.limit or 5)
    products_root = os.environ.get("ONLINE_STORE_PRODUCTS", "(default from paths.py)")
    _log(f"start apply={args.apply} limit={limit or 'all'} resume={args.resume} products={products_root}")

    work: list[tuple[Path, dict, str, str]] = []
    for pf, doc, url in _collect_rows():
        key = doc.get("unique_key") or str(pf)
        if _already_probed(doc, resume=args.resume, ok_keys=ok_keys, key=key):
            continue
        work.append((pf, doc, url, key))
        if limit and len(work) >= limit:
            break

    _log(f"queue size={len(work)}")
    if not work:
        _log("nothing to do")
        return

    if args.sequential_lock:
        _run_sequential(work, apply=args.apply, resume=args.resume, state=state)
    else:
        _run_batch_inline(work, apply=args.apply, resume=args.resume, state=state)

    _log("finished")


if __name__ == "__main__":
    main()