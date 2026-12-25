"""Email the operator when a supply job cannot finish unattended."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from app.config import settings
from app.supply.logging_util import log_event


def send_alert(subject: str, body: str) -> bool:
    to_addr = (settings.FULFILLMENT_ALERT_EMAIL or "").strip()
    if not to_addr:
        log_event(f"ALERT skipped (no FULFILLMENT_ALERT_EMAIL): {subject}")
        return False
    # Reuse fulfillment mailbox as sender when SMTP app settings are not loaded here.
    user = (settings.FULFILLMENT_GMAIL_ADDRESS or "").strip()
    password = (settings.FULFILLMENT_GMAIL_APP_PASSWORD or "").replace(" ", "")
    if not user or not password:
        log_event(f"ALERT skipped (no gmail app password): {subject}")
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = to_addr
    msg.set_content(body)
    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)
        log_event(f"ALERT sent to {to_addr}: {subject}")
        return True
    except Exception as exc:
        log_event(f"ALERT send failed: {exc}")
        return False


def send_insufficient_wallet_alert(order, product, *, balance: str, needed: str, store: str = "", url: str = "") -> bool:
    """Email the operator when the store wallet can't cover the order."""
    subject = f"Wallet too low - order {order.yandex_order_id}"
    lines = [
        "The store wallet does not have enough balance to pay this Yandex order.",
        "",
        f"Yandex order: {order.yandex_order_id}",
        f"Product: {getattr(product, 'name', '?')}",
        f"Quantity: {order.quantity}",
        f"Buyer: {order.customer_name or '?'}",
    ]
    if store:
        lines.append(f"Store: {store}")
    if url:
        lines.append(f"Store link (fund the wallet here): {url}")
    lines += [
        "",
        f"Wallet balance: {balance}",
        f"Amount needed:  {needed}",
        "",
        "Top up the wallet, then re-trigger the order from the admin page.",
    ]
    return send_alert(subject, "\n".join(lines))


def send_login_required_alert(order, product, *, store: str = "", login_url: str = "") -> bool:
    """Email the operator when a store login needs a manual captcha solve."""
    subject = f"Login needed for {store or 'store'} - order {order.yandex_order_id}"
    lines = [
        f"The supply bot could not log in to {store or 'the store'} automatically",
        "(captcha / human check). Please log in once in the Chrome profile,",
        "then resume this order's supply job.",
        "",
        f"Yandex order: {order.yandex_order_id}",
        f"Product: {getattr(product, 'name', '?')}",
        f"Store: {store or '?'}",
    ]
    if login_url:
        lines.append(f"Login page: {login_url}")
    return send_alert(subject, "\n".join(lines))
