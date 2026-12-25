"""Retry order-chat greetings before deliverDigitalGoods (every minute)."""
from __future__ import annotations

from datetime import datetime, timezone

from app.database import SessionLocal
from app import models
from app.services.order_service import OrderService


def run_greeting_retries() -> None:
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        rows = (
            db.query(models.OrderActivationDelivery)
            .filter(
                models.OrderActivationDelivery.greeting_retrying.is_(True),
                models.OrderActivationDelivery.skip_greeting.is_(False),
                models.OrderActivationDelivery.next_greeting_retry_at.isnot(None),
                models.OrderActivationDelivery.next_greeting_retry_at <= now,
            )
            .all()
        )
        if not rows:
            return

        print(f"[Greeting Retry] Processing {len(rows)} queued activation(s)")
        for row in rows:
            orders = (
                db.query(models.Order)
                .filter(
                    models.Order.yandex_order_id == row.yandex_order_id,
                    models.Order.business_id == row.business_id,
                )
                .all()
            )
            if not orders:
                db.delete(row)
                db.commit()
                continue
            if any(o.activation_code_sent for o in orders):
                db.delete(row)
                db.commit()
                continue

            svc = OrderService(db, business_id=row.business_id)
            manual_keys = row.manual_activation_keys
            if manual_keys and isinstance(manual_keys, dict):
                manual_keys = {int(k): v for k, v in manual_keys.items() if v}

            result = svc.complete_order_with_all_items(
                orders,
                manual_activation_keys=manual_keys or None,
                skip_greeting=False,
            )
            if result.get("success"):
                print(f"[Greeting Retry] ✅ Delivered order {row.yandex_order_id}")
            elif result.get("greeting_retrying"):
                print(f"[Greeting Retry] Still waiting on chat for order {row.yandex_order_id}")
            else:
                row.greeting_retrying = False
                row.greeting_last_error = (result.get("message") or "Delivery failed")[:500]
                row.next_greeting_retry_at = None
                db.commit()
                print(
                    f"[Greeting Retry] ⚠️  Stopped retry for order {row.yandex_order_id}: "
                    f"{result.get('message')}"
                )
    except Exception as e:
        print(f"[Greeting Retry] Error: {e}")
        import traceback

        traceback.print_exc()
        db.rollback()
    finally:
        db.close()