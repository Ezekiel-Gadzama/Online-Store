"""State machine: queued → buying → awaiting_email → delivering → completed."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.supply.alerts import send_alert, send_insufficient_wallet_alert, send_login_required_alert
from app.supply.buyers.registry import buyer_for
from app.supply.delivery import adapter_for
from app.supply.delivery_guard import codes_delivery_reject_reason, delivery_allowed
from app.supply.email_ingest import fetch_recent_key_mails
from app.supply.logging_util import log_event
from app.supply.offers import offers_from_product, store_id_from_url

ACTIVE = ("queued", "buying", "awaiting_3ds", "awaiting_email", "delivering")

_CHECKOUT_STORE_STATUSES = ("buying", "awaiting_3ds")


def enqueue_for_order(db: Session, order: models.Order) -> models.SupplyFulfillmentJob | None:
    existing = (
        db.query(models.SupplyFulfillmentJob)
        .filter(
            models.SupplyFulfillmentJob.order_id == order.id,
            models.SupplyFulfillmentJob.status.in_(ACTIVE + ("completed",)),
        )
        .first()
    )
    if existing:
        return existing
    job = models.SupplyFulfillmentJob(
        business_id=order.business_id,
        order_id=order.id,
        marketplace=order.marketplace or "yandex",
        marketplace_order_id=order.yandex_order_id,
        status="queued",
        attempt_log=[],
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    log_event(f"enqueued job={job.id} order={order.id} marketplace_order={order.yandex_order_id}")
    return job


def _append(job: models.SupplyFulfillmentJob, entry: dict) -> None:
    log = list(job.attempt_log or [])
    entry["at"] = datetime.utcnow().isoformat() + "Z"
    log.append(entry)
    job.attempt_log = log


def _fail(db: Session, job: models.SupplyFulfillmentJob, code: str, detail: str, alert: bool) -> None:
    job.status = "failed"
    job.error_code = code
    job.error_detail = detail[:2000]
    _append(job, {"event": "failed", "code": code, "detail": detail[:500]})
    db.commit()
    log_event(f"job={job.id} failed {code}: {detail[:200]}")
    if alert and not job.alert_sent:
        send_alert(
            f"Supply purchase failed for order {job.marketplace_order_id}",
            f"Job {job.id} failed ({code}).\n{detail[:1500]}\n"
            "Open the admin order and resume after you fix the store or 3-D Secure.",
        )
        job.alert_sent = True
        db.commit()


def resume_after_3ds(db: Session, job: models.SupplyFulfillmentJob) -> None:
    if job.status != "awaiting_3ds":
        return
    job.status = "buying"
    _append(job, {"event": "resume_after_3ds"})
    db.commit()


def _yandex_offer_ids(order: models.Order) -> set[str]:
    data = order.yandex_order_data or {}
    if isinstance(data, dict) and isinstance(data.get("order"), dict):
        data = data["order"]
    items = data.get("items") if isinstance(data, dict) else None
    found: set[str] = set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        for key in ("offerId", "shopSku"):
            value = item.get(key)
            if value:
                found.add(str(value))
    return found


def _job_checkout_store(job: models.SupplyFulfillmentJob, product: models.Product | None) -> str | None:
    """Supplier store id this job would drive in Playwright right now."""
    if job.status in _CHECKOUT_STORE_STATUSES or job.status == "queued":
        queue = (job.chosen_offer or {}).get("queue") or []
        index = int((job.chosen_offer or {}).get("index") or 0)
        if queue and 0 <= index < len(queue):
            item = queue[index]
            store = (item.get("store") or "").strip()
            if store:
                return store
            url = (item.get("url") or "").strip()
            if url:
                return store_id_from_url(url)
        if product and job.status == "queued":
            ranked = offers_from_product(product)
            if ranked:
                return ranked[0].store
    return None


def _stores_busy_in_supply_jobs(db: Session) -> set[str]:
    """Stores that already have a job in checkout / 3DS (do not open a second browser)."""
    busy: set[str] = set()
    jobs = (
        db.query(models.SupplyFulfillmentJob)
        .filter(models.SupplyFulfillmentJob.status.in_(_CHECKOUT_STORE_STATUSES))
        .all()
    )
    for job in jobs:
        order = db.query(models.Order).filter(models.Order.id == job.order_id).first()
        product = (
            db.query(models.Product).filter(models.Product.id == order.product_id).first()
            if order
            else None
        )
        store = _job_checkout_store(job, product)
        if store:
            busy.add(store)
    return busy


def _retry_same_offer_after_purchase_failure(detail: str) -> bool:
    """Keep the current offer when failure likely left headed Chrome on Eneba checkout."""
    low = (detail or "").lower()
    if not low:
        return False
    if low.startswith("goto:") or "buy_button" in low or "out_of_stock" in low:
        return False
    if "wallet_insufficient" in low or "login_required" in low:
        return False
    if "store_busy" in low:
        return True
    if "refused_non_eneba" in low or "playwright_not_installed" in low:
        return False
    resume_markers = (
        "checkout",
        "opay",
        "email_",
        "cart_",
        "payment",
        "continue_",
        "billing_",
        "quantity_adjust",
        "eneba_opay",
        "email_confirmed",
        "identity_",
        "proceed_",
        "still_on_cart",
        "paypal",
        "stage:payment",
        "stage:login",
        "wallet",
        "card_",
        "key_read",
        "labels=",
        "timeouterror",
        "stalled",
    )
    return any(marker in low for marker in resume_markers)


def _purchase_block_reason(order: models.Order, product: models.Product) -> str | None:
    if order.status in (models.OrderStatus.COMPLETED, models.OrderStatus.CANCELLED):
        return "local order is already finished"
    skus = {sku for sku in (product.yandex_market_id, product.yandex_market_sku) if sku}
    offers = _yandex_offer_ids(order)
    if not skus or not offers or not (skus & offers):
        return "product sku is not on the yandex order"
    return None


def step_job(db: Session, job: models.SupplyFulfillmentJob) -> None:
    order = db.query(models.Order).filter(models.Order.id == job.order_id).first()
    product = db.query(models.Product).filter(models.Product.id == order.product_id).first() if order else None
    if not order or not product:
        _fail(db, job, "missing_order", "order or product missing", alert=True)
        return

    if job.status in ("queued", "buying"):
        blocked = _purchase_block_reason(order, product)
        if blocked:
            job.status = "cancelled"
            job.error_code = "skipped"
            job.error_detail = blocked
            _append(job, {"event": "skipped", "detail": blocked})
            db.commit()
            log_event(f"job={job.id} skipped: {blocked}")
            return

    if job.status == "queued":
        offers = offers_from_product(product)
        if not offers:
            _fail(db, job, "no_offers", "no supply URLs", alert=True)
            return
        job.status = "buying"
        job.chosen_offer = {"queue": [o.as_dict() for o in offers], "index": 0}
        _append(job, {"event": "ranked", "count": len(offers)})
        db.commit()

    if job.status == "awaiting_3ds":
        return

    if job.status == "buying":
        saved = offers_from_product(product)
        saved_urls = {offer.url for offer in saved}
        raw_queue = list((job.chosen_offer or {}).get("queue") or [])
        index = int((job.chosen_offer or {}).get("index") or 0)
        on_saved = bool(raw_queue) and index < len(raw_queue) and (raw_queue[index].get("url") or "") in saved_urls
        if not on_saved:
            foreign = any((item.get("url") or "") not in saved_urls for item in raw_queue)
            if foreign or not raw_queue:
                raw_queue = [offer.as_dict() for offer in saved]
                index = 0
            else:
                _fail(db, job, "all_offers_failed", "every saved supply link failed", alert=True)
                return
        queue = [item for item in raw_queue if (item.get("url") or "") in saved_urls]
        if not queue or index >= len(queue):
            _fail(db, job, "all_offers_failed", "every saved supply link failed", alert=True)
            return
        job.chosen_offer = {"queue": queue, "index": index}
        offer = queue[index]
        log_event(f"job={job.id} saved_offer url={offer.get('url')}")
        buyer = buyer_for(offer.get("store") or "")
        try:
            selling_price_rub = float(order.total_amount or product.selling_price or 0) or None
        except (TypeError, ValueError):
            selling_price_rub = None
        result = buyer.purchase(
            offer.get("url") or "",
            quantity=order.quantity or 1,
            purchasable_amount=offer.get("purchasable_amount"),
            selling_price_rub=selling_price_rub,
            offer_id=offer.get("offer_id"),
        )
        if result.status == "failed" and "price_too_high" in (result.detail or ""):
            log_event(
                f"job={job.id} price_too_high store={offer.get('store')} "
                f"selling={selling_price_rub}"
            )
        _append(job, {"event": "purchase", "store": offer.get("store"), "status": result.status, "detail": result.detail})
        if result.status == "failed" and (result.detail or "").startswith("wallet_insufficient"):
            extra = result.extra or {}
            send_insufficient_wallet_alert(
                order,
                product,
                balance=str(extra.get("balance") or "?"),
                needed=str(extra.get("needed") or "?"),
                store=offer.get("store") or "",
                url=offer.get("url") or "",
            )
        if result.status == "failed" and (result.detail or "").startswith("login_required"):
            if not job.alert_sent:
                login_url = ""
                if "url=" in (result.detail or ""):
                    login_url = (result.detail or "").split("url=", 1)[1]
                send_login_required_alert(
                    order,
                    product,
                    store=offer.get("store") or "",
                    login_url=login_url or (offer.get("url") or ""),
                )
                job.alert_sent = True
                db.commit()
            # Fall through: the advance logic below moves to the next store.
        if result.status == "needs_3ds":
            job.status = "awaiting_3ds"
            job.chosen_offer = {"queue": queue, "index": index}
            db.commit()
            if not job.alert_sent:
                send_alert(
                    f"3-D Secure needed for order {job.marketplace_order_id}",
                    "Card payment is waiting for bank approval. Approve it, then click Resume in the admin order.",
                )
                job.alert_sent = True
                db.commit()
            return
        if result.status != "paid":
            keep_offer = result.status == "failed" and _retry_same_offer_after_purchase_failure(
                result.detail or ""
            )
            next_index = index if keep_offer else index + 1
            if keep_offer:
                log_event(f"job={job.id} keeping offer index for checkout resume")
            job.chosen_offer = {"queue": queue, "index": next_index}
            db.commit()
            return
        job.supplier_order_ref = result.supplier_order_ref
        # Learn the real checkout cost (incl. eneba service fee) and refresh the
        # product's cost + selling price (cost + 50% markup) for future orders.
        checkout_rub = ((result.extra or {}).get("checkout_total_rub"))
        if checkout_rub:
            try:
                real_cost = float(checkout_rub)
                if real_cost > 0:
                    product.cost_price = round(real_cost, 2)
                    product.selling_price = round(real_cost * 1.5, 2)
                    log_event(
                        f"job={job.id} learned checkout cost={real_cost} "
                        f"selling={product.selling_price}"
                    )
            except (TypeError, ValueError):
                pass
        codes = [str(c).strip() for c in ((result.extra or {}).get("codes") or []) if str(c).strip()]
        if codes:
            job.parsed_payload = {"codes": codes, "extras": []}
            job.status = "delivering"
            db.commit()
        else:
            job.status = "awaiting_email"
            job.email_deadline_at = datetime.now(timezone.utc) + timedelta(minutes=settings.SUPPLY_EMAIL_WAIT_MINUTES)
            job.alert_sent = False
            db.commit()
            return

    if job.status == "awaiting_email":
        deadline = job.email_deadline_at
        if deadline is not None:
            if deadline.tzinfo is None:
                deadline = deadline.replace(tzinfo=timezone.utc)
            else:
                deadline = deadline.astimezone(timezone.utc)
        if deadline and datetime.now(timezone.utc) > deadline:
            _fail(db, job, "email_timeout", "key email did not arrive within 30 minutes", alert=True)
            return
        since = None
        if deadline:
            # 5-min buffer: the key email can arrive a few seconds before the
            # deadline is recorded, so look slightly before the order time.
            since = deadline - timedelta(minutes=settings.SUPPLY_EMAIL_WAIT_MINUTES + 5)
        mails = fetch_recent_key_mails(since=since)
        queue = (job.chosen_offer or {}).get("queue") or []
        index = int((job.chosen_offer or {}).get("index") or 0)
        store = (queue[min(index, len(queue) - 1)] or {}).get("store") if queue else ""
        if store:
            mails = [mail for mail in mails if mail.store_id == store]
        ref = (job.supplier_order_ref or "").strip().lower()
        if ref:
            mails = [
                mail
                for mail in mails
                if (mail.supplier_order_ref or "").lower() == ref
                or ref in (mail.subject or "").lower()
            ]
        if not mails:
            return
        parsed = mails[-1]
        link_mode = False
        if not parsed.codes and parsed.reveal_url:
            # Shops like Eneba email a redeem link, not a key. Deliver the link
            # as the code and let the product's activation template walk the
            # buyer through opening it. Never drive a browser to reveal it.
            parsed.codes = [parsed.reveal_url]
            link_mode = True
        if not parsed.codes:
            return
        job.parsed_payload = {
            "codes": parsed.codes,
            "extras": [],
            "supplier_order_ref": parsed.supplier_order_ref,
            "source": "email_ingest",
            "link_mode": link_mode,
        }
        job.status = "delivering"
        db.commit()

    if job.status == "delivering":
        payload = job.parsed_payload or {}
        codes = payload.get("codes") or []
        if not codes:
            _fail(db, job, "no_codes", "email had no key", alert=True)
            return
        blocked = delivery_allowed(job)
        if blocked:
            _fail(db, job, "deliver_blocked", blocked, alert=True)
            return
        bad_code = codes_delivery_reject_reason(codes, product)
        if bad_code:
            _fail(db, job, "deliver_blocked", bad_code, alert=True)
            return
        adapter = adapter_for(job.marketplace)
        try:
            result = adapter.deliver(db, order, product, codes, payload.get("extras") or [])
        except Exception as exc:
            _fail(db, job, "deliver_error", str(exc), alert=True)
            return
        if not result.get("success"):
            _fail(db, job, "deliver_rejected", result.get("message") or "delivery failed", alert=True)
            return
        job.status = "completed"
        _append(job, {"event": "delivered"})
        db.commit()
        log_event(f"job={job.id} completed marketplace_order={job.marketplace_order_id}")


def process_pending(db: Session, limit: int = 5) -> int:
    candidates = (
        db.query(models.SupplyFulfillmentJob)
        .filter(models.SupplyFulfillmentJob.status.in_(("queued", "buying", "awaiting_email", "delivering")))
        .order_by(models.SupplyFulfillmentJob.id.asc())
        .limit(200)
        .all()
    )
    reserved_stores = _stores_busy_in_supply_jobs(db)
    picked: list[models.SupplyFulfillmentJob] = []
    for job in candidates:
        order = db.query(models.Order).filter(models.Order.id == job.order_id).first()
        if not order or order.status in (models.OrderStatus.COMPLETED, models.OrderStatus.CANCELLED):
            continue
        product = None
        if job.status in ("queued", "buying"):
            product = db.query(models.Product).filter(models.Product.id == order.product_id).first()
            if not product or _purchase_block_reason(order, product):
                continue
            store = _job_checkout_store(job, product)
            if store and store in reserved_stores:
                continue
            if store:
                reserved_stores.add(store)
        picked.append(job)
        if len(picked) >= limit:
            break
    for job in picked:
        step_job(db, job)
    return len(picked)


def pick_pending_job_ids(db: Session, limit: int = 3) -> list[int]:
    """Return up to ``limit`` job ids ready to process (no purchase block)."""
    candidates = (
        db.query(models.SupplyFulfillmentJob)
        .filter(models.SupplyFulfillmentJob.status.in_(("queued", "buying", "awaiting_email", "delivering")))
        .order_by(models.SupplyFulfillmentJob.id.asc())
        .limit(200)
        .all()
    )
    ids: list[int] = []
    reserved_stores = _stores_busy_in_supply_jobs(db)
    for job in candidates:
        order = db.query(models.Order).filter(models.Order.id == job.order_id).first()
        if not order or order.status in (models.OrderStatus.COMPLETED, models.OrderStatus.CANCELLED):
            continue
        if job.status in ("queued", "buying"):
            product = db.query(models.Product).filter(models.Product.id == order.product_id).first()
            if not product or _purchase_block_reason(order, product):
                continue
            store = _job_checkout_store(job, product)
            if store and store in reserved_stores:
                continue
            if store:
                reserved_stores.add(store)
        ids.append(job.id)
        if len(ids) >= limit:
            break
    return ids
