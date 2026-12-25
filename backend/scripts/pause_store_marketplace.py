"""Hide all Yandex offers for a store and clear sales-boost bids (pause storefront)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Set

import httpx

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.database import SessionLocal
from app import models
from app.services.yandex_api import YandexMarketAPI
from app.yandex_campaigns import next_page_token


def _offer_id(row: dict) -> str | None:
    if row.get("offerId"):
        return str(row["offerId"])
    offer = row.get("offer") or {}
    if isinstance(offer, dict) and offer.get("shopSku"):
        return str(offer["shopSku"])
    if row.get("shopSku"):
        return str(row["shopSku"])
    mapping = row.get("mapping") or {}
    if isinstance(mapping, dict) and mapping.get("shopSku"):
        return str(mapping["shopSku"])
    return None


def _campaign_offer_ids(api: YandexMarketAPI) -> List[str]:
    if not api.campaign_id:
        return []
    url = f"{api.base_url}/v2/campaigns/{api.campaign_id}/offers"
    ids: List[str] = []
    seen: Set[str] = set()
    page_token = None
    while True:
        params: dict = {"limit": 100}
        if page_token:
            params["page_token"] = page_token
        response = api._make_request(
            "POST",
            url,
            params=params,
            json={},
            headers=api._get_headers(),
            timeout=60.0,
        )
        response.raise_for_status()
        data = response.json()
        for row in api._offers_from_response(data):
            oid = _offer_id(row)
            if oid and oid not in seen:
                seen.add(oid)
                ids.append(oid)
        page_token = next_page_token(data)
        if not page_token:
            break
    return ids


def list_offer_ids(api: YandexMarketAPI) -> List[str]:
    seen: Set[str] = set()
    ids: List[str] = []
    if api.store_id:
        db = SessionLocal()
        try:
            rows = (
                db.query(models.Product)
                .filter(models.Product.store_id == api.store_id)
                .all()
            )
            for p in rows:
                oid = (p.yandex_market_sku or p.yandex_market_id or "").strip()
                if oid and oid not in seen:
                    seen.add(oid)
                    ids.append(oid)
        finally:
            db.close()
    if ids:
        return ids
    return _campaign_offer_ids(api)


def hide_offers(api: YandexMarketAPI, offer_ids: List[str]) -> int:
    if not api.campaign_id:
        raise ValueError("campaign_id required to hide offers")
    url = f"{api.base_url}/v2/campaigns/{api.campaign_id}/hidden-offers"
    hidden = 0
    for i in range(0, len(offer_ids), 200):
        batch = offer_ids[i : i + 200]
        payload = {"hiddenOffers": [{"offerId": oid} for oid in batch]}
        response = api._make_request(
            "POST", url, json=payload, headers=api._get_headers(), timeout=60.0
        )
        response.raise_for_status()
        hidden += len(batch)
    return hidden


def zero_sales_boost_bids(api: YandexMarketAPI, skus: List[str]) -> int:
    if not skus:
        return 0
    info_url = f"{api.base_url}/v2/businesses/{api.business_id}/bids/info"
    put_url = f"{api.base_url}/v2/businesses/{api.business_id}/bids"
    headers = api._get_headers()
    active: Set[str] = set()
    try:
        page_token = None
        while True:
            body: dict = {}
            if page_token:
                body["page_token"] = page_token
            r = httpx.post(info_url, headers=headers, json=body, timeout=60.0)
            if r.status_code == 404:
                break
            r.raise_for_status()
            data = r.json()
            result = data.get("result") or data
            for row in result.get("bids") or result.get("offers") or []:
                sku = row.get("sku") or row.get("shopSku") or row.get("offerId")
                bid = row.get("bid")
                if sku and bid and int(bid) > 0:
                    active.add(str(sku))
            page_token = next_page_token(data)
            if not page_token:
                break
    except httpx.HTTPError as exc:
        print(f"bids/info skipped: {exc}")

    targets = sorted(active) if active else sorted(set(skus))
    updated = 0
    for i in range(0, len(targets), 1500):
        batch = targets[i : i + 1500]
        payload = {"bids": [{"sku": sku, "bid": 0} for sku in batch]}
        r = httpx.put(put_url, headers=headers, json=payload, timeout=120.0)
        if r.status_code in (403, 404):
            print(f"PUT bids not available ({r.status_code}) — disable sales boost in cabinet if needed.")
            break
        r.raise_for_status()
        updated += len(batch)
    return updated


def mark_db_inactive(store_id: int) -> int:
    db = SessionLocal()
    try:
        n = (
            db.query(models.Product)
            .filter(models.Product.store_id == store_id, models.Product.is_active.is_(True))
            .update({models.Product.is_active: False}, synchronize_session=False)
        )
        db.commit()
        return int(n or 0)
    finally:
        db.close()


def probe_shows_boost(api: YandexMarketAPI) -> None:
    """Best-effort: Partner API has no documented pause for impression boost campaigns."""
    paths = [
        f"/v2/businesses/{api.business_id}/show-boost/campaigns",
        f"/v2/businesses/{api.business_id}/shows-boost/campaigns",
    ]
    headers = api._get_headers()
    for path in paths:
        url = f"{api.base_url}{path}"
        for method in ("GET", "POST"):
            try:
                if method == "GET":
                    r = httpx.get(url, headers=headers, timeout=30.0)
                else:
                    r = httpx.post(url, headers=headers, json={}, timeout=30.0)
                print(f"shows-boost probe {method} {path}: {r.status_code}")
                if r.status_code == 200:
                    print(r.text[:500])
            except httpx.HTTPError as exc:
                print(f"shows-boost probe {path}: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", default="easyplay")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--skip-hide", action="store_true")
    parser.add_argument("--skip-bids", action="store_true")
    args = parser.parse_args()
    if not args.dry_run and not args.apply:
        print("Pass --dry-run or --apply")
        sys.exit(1)

    db = SessionLocal()
    try:
        store = (
            db.query(models.MarketStore)
            .filter(models.MarketStore.name.ilike(f"%{args.store}%"))
            .order_by(models.MarketStore.id.asc())
            .first()
        )
        if not store:
            print(f"No store matching {args.store!r}")
            sys.exit(1)
        api = YandexMarketAPI(
            business_id=store.owner_id, db=db, store_id=store.id
        )
        offer_ids = list_offer_ids(api)
        print(f"Store {store.name!r} (id={store.id}): {len(offer_ids)} offer(s) to hide")

        if args.dry_run:
            print("Dry run — no changes.")
            probe_shows_boost(api)
            return

        if not args.skip_hide and offer_ids:
            n = hide_offers(api, offer_ids)
            print(f"Hidden {n} offer(s) on Yandex.")
            marked = mark_db_inactive(store.id)
            print(f"Set is_active=False for {marked} product(s) in DB.")
        if not args.skip_bids:
            z = zero_sales_boost_bids(api, offer_ids)
            print(f"Set sales-boost bid=0 for {z} SKU(s).")
        probe_shows_boost(api)
        print(
            "\nImpression boost (Буст показов): no public API to pause cabinet campaigns — "
            "turn off in partner.market.yandex.ru → Продвижение → Буст показов (Status off)."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()