"""Playwright checkout through CHROME_PROXY. Card fields are typed, never logged."""
from __future__ import annotations

import os
import re
import socket
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from app.config import settings
from app.supply.buyers.base import BaseShopBuyer, PurchaseResult
from app.supply.logging_util import log_event
from app.supply.monitor import PageWatchdog
from app.supply.store_checkout_lock import release_store_checkout, try_acquire_store_checkout

# Cap concurrent browser checkouts (each holds a Chrome tab). Orders beyond this
# wait their turn instead of piling up tabs/processes.
_CHECKOUT_SEMAPHORE = threading.BoundedSemaphore(int(os.environ.get("SUPPLY_MAX_CONCURRENCY", "3")))


def _supply_browser_headed() -> bool:
    """Visible window on this laptop. A VPS run stays headless unless the flag is set."""
    flag = (os.environ.get("SUPPLY_BROWSER_HEADED") or "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    if flag in ("0", "false", "no", "off"):
        return False
    return os.name == "nt"


def _keep_browser_open() -> bool:
    return (os.environ.get("SUPPLY_BROWSER_KEEP_OPEN") or "").strip() == "1" and _supply_browser_headed()


def _stop_before_pay() -> bool:
    """Dry-run: reach Eneba checkout, select card for service-fee totals, never pay or fill card."""
    return (os.environ.get("SUPPLY_STOP_BEFORE_PAY") or "").strip() in ("1", "true", "yes", "on")


def _use_fake_card_secrets() -> bool:
    """Use invalid exp/CVC so a test submit is declined (no real charge)."""
    flag = (os.environ.get("SUPPLY_USE_FAKE_CARD_SECRETS") or "").strip().lower()
    if flag in ("1", "true", "yes", "on"):
        return True
    return _stop_before_pay()


def _resolve_card_secrets(pan: str, exp: str, cvc: str) -> tuple[str, str, str]:
    """PAN may stay configured; exp/CVC are replaced in dry-run / fake-secret mode."""
    if _use_fake_card_secrets():
        log_event("checkout using fake card exp/cvc (decline expected)")
        return pan, "12/39", "000"
    return pan, exp, cvc


_STORE_CARD_LABELS: dict[str, tuple[str, ...]] = {
    "instant_gaming": ("Card", "Credit or debit card", "Debit or credit card"),
    "cdkeys": ("Credit/Debit Card", "Credit or debit card", "Card", "Pay by Card"),
    "mmoga": ("Credit Card", "Kreditkarte", "Credit card", "Debit or credit card", "Card"),
    "g2a": ("Credit/debit card", "Credit or debit card", "Debit or credit card", "Card"),
    "gamivo": ("Card", "Credit card", "Credit or debit card", "Debit or credit card"),
    "kinguin": ("Credit or debit card", "Debit or credit card", "Card"),
    "recharge": ("Card", "Credit or debit card", "Debit or credit card"),
    "startselect": ("Card", "Credit card", "Debit or credit card"),
    "playasia": ("Credit Card", "Card", "Credit or debit card"),
    "hrk": ("Card", "Credit or debit card", "Debit or credit card"),
    "difmark": ("Card", "Credit card", "Credit or debit card"),
    "nuuvem": ("Cartão", "Card", "Credit or debit card"),
    "driffle": ("Card", "Credit or debit card", "Debit or credit card"),
    "loaded": ("Card", "Credit or debit card", "Debit or credit card"),
    "k4g": ("Card", "Credit or debit card", "Debit or credit card"),
    "electronicfirst": ("Card", "Credit or debit card", "Debit or credit card"),
    "gameflip": ("Card", "Credit or debit card", "Debit or credit card"),
}

_GENERIC_CHECKOUT_STORES = frozenset(
    {
        "recharge",
        "startselect",
        "playasia",
        "hrk",
        "difmark",
        "nuuvem",
        "driffle",
        "loaded",
        "k4g",
        "electronicfirst",
        "gameflip",
        "offgamers",
        "seagm",
    }
)


def _wallet_only() -> bool:
    """Non-Eneba stores: only pay with the store's own wallet (no card/opay)."""
    flag = (os.environ.get("SUPPLY_WALLET_ONLY") or "").strip().lower()
    if flag in ("0", "false", "no", "off"):
        return False
    return True


def _debugging_port_open(port: int) -> bool:
    probe = socket.socket()
    try:
        return probe.connect_ex(("127.0.0.1", port)) == 0
    finally:
        probe.close()


def _chrome_profile_args() -> list[str]:
    """Chrome profile args. Chrome 136+ blocks remote debugging on the default
    user-data dir, so we use a COPIED real profile (its cookies/logins carry
    over). Override with CHROME_USER_DATA_DIR + CHROME_PROFILE_DIRECTORY, or
    CHROME_PROFILE_DIR."""
    user_data = (os.environ.get("CHROME_USER_DATA_DIR") or "").strip()
    profile_dir = (os.environ.get("CHROME_PROFILE_DIRECTORY") or "").strip()
    single = (os.environ.get("CHROME_PROFILE_DIR") or "").strip()
    if user_data:
        args = [f"--user-data-dir={user_data}"]
        if profile_dir:
            args.append(f"--profile-directory={profile_dir}")
        return args
    if single:
        return [f"--user-data-dir={single}"]
    copied = Path(os.environ.get("LOCALAPPDATA", "")) / "OnlineStoreChromeProfile"
    if (copied / "Default").is_dir():
        return [f"--user-data-dir={copied}", "--profile-directory=Default"]
    base = Path(os.environ.get("LOCALAPPDATA", os.environ.get("TEMP", "."))) / "OnlineStoreChrome"
    base.mkdir(parents=True, exist_ok=True)
    return [f"--user-data-dir={base}"]


def _launch_chromium(pw, proxy: str | None):
    exe = (os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE") or "").strip()
    headed = _supply_browser_headed()
    if _keep_browser_open():
        port = 9333
        chrome = exe or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        if not _debugging_port_open(port):
            args = [
                chrome,
                f"--remote-debugging-port={port}",
                *_chrome_profile_args(),
                "--new-window",
                "--window-size=1280,900",
                "--window-position=80,40",
                "--no-first-run",
                "--no-default-browser-check",
                # Never load extensions (MetaMask/OKX wallets, etc.) in the
                # checkout browser — they are a security risk and get restored
                # as tabs on relaunch.
                "--disable-extensions",
            ]
            if proxy:
                # Local split proxy: route via its PAC so only the sites.txt
                # store domains go through the VPN; everything else is direct.
                args.append("--proxy-pac-url=" + proxy.rstrip("/") + "/proxy.pac")
            subprocess.Popen(args, creationflags=0x00000008 | 0x00000200, close_fds=True)
            for _ in range(40):
                if _debugging_port_open(port):
                    break
                time.sleep(0.25)
        log_event(
            "browser executable="
            + chrome
            + " headed=1 proxy="
            + ("none" if not proxy else "configured")
            + " keep=1"
        )
        return pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    launch_args = {"headless": not headed, "proxy": {"server": proxy} if proxy else None}
    if headed:
        launch_args["args"] = ["--window-size=1280,900", "--window-position=80,40"]
    if exe:
        launch_args["executable_path"] = exe
    log_event(
        "browser executable="
        + (exe or "playwright-default")
        + " headed="
        + str(int(headed))
        + " proxy="
        + ("none" if not proxy else "configured")
    )
    return pw.chromium.launch(**launch_args)


def _is_eneba_product_listing_url(url: str) -> bool:
    """Locale product path (e.g. /us/foo-key-global), not cart/checkout."""
    low = (url or "").lower()
    if "eneba.com" not in low:
        return False
    if "/checkout" in low or "/cart" in low:
        return False
    if "opay" in low:
        return False
    path = urlparse(low).path or ""
    return bool(re.match(r"^/[a-z]{2}(-[a-z]{2})?/", path))


def _eneba_tab_priority(page) -> int:
    try:
        if page.is_closed():
            return -1
        if _on_opay_hosted_page(page):
            return 40
        url = (page.url or "").lower()
        if "/checkout/payment" in url or "/checkout/billing" in url:
            return 35
        if "/checkout" in url:
            return 30
        if "eneba.com" in url:
            return 10
        if "opay" in url:
            return 40
    except Exception:
        return -1
    return 0


def _best_eneba_context_page(context, fallback=None):
    best = None
    best_pri = -1
    for candidate in context.pages:
        pri = _eneba_tab_priority(candidate)
        if pri > best_pri:
            best_pri = pri
            best = candidate
    if best_pri >= 30 and best is not None:
        return best
    if fallback is not None:
        try:
            if not fallback.is_closed() and _eneba_tab_priority(fallback) >= 30:
                return fallback
        except Exception:
            pass
    if best is not None and best_pri >= 10:
        return best
    return best if best is not None else fallback


def _checkout_page(browser):
    if _keep_browser_open() and browser.contexts:
        context = browser.contexts[0]
        blank_urls = ("about:blank", "chrome://newtab/", "chrome://new-tab-page/")
        picked = _best_eneba_context_page(context)
        if picked is not None:
            return picked
        for candidate in reversed(context.pages):
            try:
                if candidate.is_closed():
                    continue
                url = (candidate.url or "").lower()
                if url and not any(url.startswith(prefix) for prefix in blank_urls):
                    return candidate
            except Exception:
                continue
        if context.pages:
            return context.pages[0]
        return context.new_page()
    return browser.new_page()


def _page_host_url(page) -> str:
    try:
        return (page.url or "").lower()
    except Exception:
        return ""


def _resolve_eneba_page(page):
    """Headed Chrome via CDP may close the product tab when checkout opens in another."""
    try:
        context = page.context
    except Exception:
        return page
    picked = _best_eneba_context_page(context, page)
    if picked is not None:
        return picked
    for candidate in reversed(context.pages):
        try:
            if not candidate.is_closed():
                return candidate
        except Exception:
            continue
    return context.new_page()


def _eneba_on_checkout_path(page) -> bool:
    url = (page.url or "").lower()
    if "/checkout" in url:
        return True
    if _on_opay_hosted_page(page):
        return True
    if _is_eneba_product_listing_url(page.url or ""):
        return False
    low = _body_text(page).lower()
    return any(
        marker in low
        for marker in (
            "opay wallet",
            "pay with paypal",
            "credit or debit card",
            "payment method",
        )
    )


def _eneba_funnel_url(url: str) -> bool:
    """Eneba cart, checkout, or payment — do not reopen the product listing in the same attempt."""
    low = (url or "").lower()
    if "opay" in low and "eneba.com" not in low:
        return True
    if "eneba.com" not in low:
        return False
    if "/checkout" in low or "/cart" in low:
        return True
    return False


def _eneba_should_resume_session(page) -> bool:
    """True when the browser already holds an in-progress Eneba purchase (any funnel step)."""
    try:
        url = page.url or ""
    except Exception:
        return False
    if _eneba_funnel_url(url):
        return True
    if _on_opay_hosted_page(page):
        return True
    if _eneba_on_cart_step(page):
        return True
    return _eneba_on_checkout_path(page)


def _eneba_already_on_checkout_payment(page) -> bool:
    return _eneba_should_resume_session(page)


def _hold_visible_checkout(page, stall_seconds: float = 120.0) -> None:
    """Leave the laptop window up after a rejected card or 3-D Secure so a human
    can intervene. End early (restart) if the page stops changing."""
    if not _supply_browser_headed():
        return
    try:
        watchdog = PageWatchdog(page, stall_seconds=stall_seconds)
        held = 0.0
        while held < 600.0:  # never hold more than 10 minutes
            if watchdog.poll():
                log_event("headed hold ended early: checkout stalled")
                return
            page.wait_for_timeout(3000)
            held += 3.0
    except Exception:
        log_event("headed hold skipped")


def _proxy_attempts() -> list[str | None]:
    """Use the split proxy (PAC) first for all stores; direct as fallback."""
    proxy = (settings.CHROME_PROXY or "").strip() or None
    if os.name == "nt" and proxy:
        host = (urlparse(proxy).hostname or "").lower()
        if host not in ("127.0.0.1", "localhost"):
            log_event("skipping non-local proxy")
            proxy = None
    return [proxy, None] if proxy else [None]


def run_checkout(
    buyer: BaseShopBuyer,
    url: str,
    quantity: int = 1,
    *,
    purchasable_amount: dict | None = None,
    selling_price_rub: float | None = None,
    offer_id: str | None = None,
) -> PurchaseResult:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return PurchaseResult("failed", detail="playwright_not_installed")

    email, password = buyer.credentials()
    pan = (settings.FULFILLMENT_CARD_PAN or "").replace(" ", "")
    exp = (settings.FULFILLMENT_CARD_EXP or "").strip()
    cvc = (settings.FULFILLMENT_CARD_CVC or "").strip()
    want_qty = max(1, int(quantity or 1))
    store_slot = (buyer.store_id or "generic").strip() or "generic"
    log_event(f"checkout start store={store_slot} url={url} qty={want_qty}")
    if not try_acquire_store_checkout(store_slot):
        return PurchaseResult("failed", detail=f"store_busy store={store_slot}")
    _CHECKOUT_SEMAPHORE.acquire()
    try:
        with sync_playwright() as pw:
            browser = None
            page = None
            stage = "goto"
            try:
                wanted_host = (urlparse(url).netloc or "").lower()
                if buyer.store_id == "eneba" and not wanted_host.endswith("eneba.com"):
                    return PurchaseResult("failed", detail=f"refused_non_eneba {wanted_host}")
                open_error = "not_opened"
                resume_checkout = False
                for attempt_proxy in _proxy_attempts():
                    if browser is not None and not _keep_browser_open():
                        browser.close()
                    browser = _launch_chromium(pw, attempt_proxy)
                    page = _checkout_page(browser)
                    page = _resolve_eneba_page(page)
                    if _page_is_eneba_reveal(page):
                        log_event("left reveal page alone")
                        page = page.context.new_page()
                    if buyer.store_id == "eneba" and _eneba_should_resume_session(page):
                        log_event(
                            "checkout skip goto resume funnel url="
                            + ((page.url or "")[:160])
                        )
                        resume_checkout = True
                        open_error = ""
                        break
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    except Exception as exc:
                        open_error = type(exc).__name__
                        log_event(f"checkout open failed {open_error}")
                        continue
                    opened_host = (urlparse(page.url).netloc or "").lower()
                    log_event(f"checkout opened host={opened_host}")
                    if buyer.store_id == "eneba" and not opened_host.endswith("eneba.com"):
                        open_error = f"wrong_host {opened_host}"
                        log_event(f"checkout open failed {open_error}")
                        continue
                    open_error = ""
                    break
                if open_error:
                    return PurchaseResult("failed", detail=f"goto:{open_error}")
                _dismiss_overlays(page)
                if _page_access_blocked(page) and not _wait_past_bot_wall(page):
                    return PurchaseResult(
                        "failed",
                        detail="login_required store="
                        + (buyer.store_id or "")
                        + " url="
                        + (page.url or "")[:160],
                    )
                if not resume_checkout:
                    if getattr(buyer, "cart_url", None):
                        try:
                            page.goto(buyer.cart_url, wait_until="domcontentloaded", timeout=45000)
                            page.wait_for_timeout(3000)
                            cleared = _clear_cart(page)
                            if cleared:
                                log_event(f"cart cleared items={cleared}")
                            _reconcile_cart_lines(page, buyer.store_id, url, want_qty)
                            page.goto(url, wait_until="domcontentloaded", timeout=60000)
                            page.wait_for_timeout(3000)
                            _dismiss_overlays(page)
                            _wait_past_bot_wall(page)
                            if _page_access_blocked(page):
                                return PurchaseResult(
                                    "failed",
                                    detail="login_required store="
                                    + (buyer.store_id or "")
                                    + " url="
                                    + (page.url or "")[:160],
                                )
                        except Exception as exc:
                            log_event(f"cart clear skipped {type(exc).__name__}")
                    if buyer.store_id == "eneba":
                        for _ in range(12):
                            _dismiss_overlays(page)
                            if _visible_first(page.get_by_role("button", name="Buy now")):
                                break
                            page.wait_for_timeout(750)
                    if _page_access_blocked(page) and not _wait_past_bot_wall(page):
                        return PurchaseResult(
                            "failed",
                            detail="login_required store="
                            + (buyer.store_id or "")
                            + " url="
                            + (page.url or "")[:160],
                        )
                    if _listing_out_of_stock(page, buyer.store_id):
                        return PurchaseResult("out_of_stock", detail="listing says out of stock")

                    stage = "amount"
                    from app.supply.purchasable_amount import apply_purchasable_amount

                    if purchasable_amount and not apply_purchasable_amount(
                        page, buyer.store_id, purchasable_amount
                    ):
                        return PurchaseResult("failed", detail="purchasable_amount_failed")

                    stage = "buy"
                    clicked = False
                    if buyer.store_id == "eneba":
                        page = _resolve_eneba_page(page)
                        if _eneba_should_resume_session(page):
                            log_event("checkout skip buy resume funnel")
                            resume_checkout = True
                        else:
                            if not _eneba_force_quantity(page, want_qty):
                                return PurchaseResult("failed", detail="quantity_adjust_failed")
                            clicked = _click_eneba_buy_once(page, buyer.buy_button_texts, offer_id=offer_id)
                    elif buyer.store_id == "recharge":
                        if not purchasable_amount:
                            _recharge_pick_denomination(page)
                        clicked = _click_recharge_buy_now(page)
                    else:
                        target, label = _find_buy_button(page, buyer)
                        if target is not None:
                            try:
                                target.scroll_into_view_if_needed(timeout=2500)
                            except Exception:
                                pass
                            if _safe_click(target) or _js_click_label(page, label or ""):
                                clicked = True
                    if not resume_checkout and not clicked:
                        return PurchaseResult("failed", detail="buy_button_not_found")

                    if not resume_checkout:
                        # Cloudflare may challenge the add-to-cart navigation; pause
                        # so a human can verify, then continue.
                        _wait_past_bot_wall(page)
                        if _page_access_blocked(page):
                            return PurchaseResult(
                                "failed",
                                detail="login_required store="
                                + (buyer.store_id or "")
                                + " url="
                                + (page.url or "")[:160],
                            )
                        if buyer.store_id == "eneba":
                            try:
                                page.wait_for_url(re.compile(r"checkout", re.I), timeout=15000)
                            except Exception:
                                page.wait_for_timeout(2000)
                        else:
                            _post_buy_navigate(page, buyer, email, password)
                            if _is_paypal_page(page):
                                log_event(f"checkout {buyer.store_id} redirected to PayPal")
                                return PurchaseResult("failed", detail="paypal_redirect")
                            if not _reconcile_cart_lines(page, buyer.store_id, url, want_qty):
                                return PurchaseResult("failed", detail="cart_line_missing")
                        if buyer.store_id == "eneba":
                            for _ in range(40):
                                page = _resolve_eneba_page(page)
                                if "/checkout" in (page.url or ""):
                                    break
                                page.wait_for_timeout(500)
                else:
                    page = _resolve_eneba_page(page)
                    log_event("checkout resumed on payment step")
                try:
                    page.get_by_text("Wallet", exact=False).first.wait_for(state="visible", timeout=12000)
                except Exception:
                    page.wait_for_timeout(2000)
                if _needs_login(page, buyer.store_id) and email and password:
                    stage = "login"
                    _try_login(page, email, password, page.url, buyer.store_id)
                    _dismiss_overlays(page)
                    if buyer.store_id == "mmoga" and "login.php" in (page.url or "").lower():
                        _mmoga_to_payment(page, email, password)
                if _needs_login(page, buyer.store_id):
                    return PurchaseResult(
                        "failed",
                        detail="login_required store="
                        + (buyer.store_id or "")
                        + " url="
                        + (page.url or "")[:160],
                    )
                stage = "payment"
                page = _resolve_eneba_page(page)
                _reach_payment(page, buyer.store_id)
                page = _resolve_eneba_page(page)
                if not _reconcile_cart_lines(page, buyer.store_id, url, want_qty):
                    if buyer.store_id != "eneba" or _eneba_on_cart_step(page):
                        return PurchaseResult("failed", detail="cart_quantity_adjust_failed")
                if buyer.store_id == "eneba" and _eneba_on_cart_step(page):
                    if not _eneba_force_quantity(page, want_qty):
                        return PurchaseResult("failed", detail="quantity_adjust_failed")
                # Eneba service fee depends on payment method — select card before reading totals.
                if buyer.store_id == "eneba" and (
                    _stop_before_pay() or selling_price_rub
                ):
                    if not _eneba_prepare_card_payment_for_price(page, want_qty):
                        if _stop_before_pay():
                            return PurchaseResult("failed", detail="eneba_price_probe_prep_failed")
                # Price guard: never buy when the checkout cost would not leave enough
                # margin vs. the order's selling price (default: cost must be < 25%).
                if selling_price_rub and _checkout_total_too_high(page, selling_price_rub):
                    return PurchaseResult("failed", detail="price_too_high")
                if buyer.store_id == "eneba":
                    if _stop_before_pay():
                        total_rub, breakdown = _eneba_read_probe_total(page)
                        extra: dict = {}
                        if breakdown:
                            extra["cart_breakdown"] = {
                                k: {"currency": v[0], "amount": v[1]} for k, v in breakdown.items()
                            }
                            for src_key, dst_key in (
                                ("sub_total", "checkout_subtotal_rub"),
                                ("service_fee", "checkout_service_fee_rub"),
                            ):
                                row = breakdown.get(src_key)
                                if row:
                                    rate = _CURRENCY_TO_RUB.get(row[0])
                                    if rate:
                                        extra[dst_key] = round(row[1] * rate, 2)
                        if total_rub is not None:
                            extra["checkout_total_rub"] = total_rub
                        log_event(
                            "dry-run: eneba at payment step, stopped before pay"
                            + (f" total_rub={total_rub:g}" if total_rub else "")
                        )
                        return PurchaseResult(
                            "failed",
                            detail="dry_run_eneba_total_captured",
                            extra=extra,
                        )
                    method = _pick_payment_method(page)
                    log_event(f"checkout payment method={method}")
                    if method == "opay":
                        result = _eneba_finish_payment_opay(page)
                    elif pan and exp and cvc:
                        result = _eneba_finish_payment(
                            page,
                            pan,
                            exp,
                            cvc,
                            (settings.FULFILLMENT_CARD_NAME or "").strip(),
                        )
                    else:
                        return PurchaseResult("failed", detail="card_not_configured")
                    opened_host = (urlparse(page.url).netloc or "").lower()
                    result.detail = (result.detail + f" host={opened_host}").strip()
                    # Record the checkout total (incl. eneba service fee) so the
                    # orchestrator can use it as the real cost before the +50% markup.
                    total_rub = _read_checkout_total_rub(page)
                    if total_rub is not None:
                        result.extra = {**(result.extra or {}), "checkout_total_rub": total_rub}
                    return result
                if page.locator(".ReactModal__Content").count():
                    if not _save_billing_modal(page):
                        return PurchaseResult("failed", detail="billing_state_not_in_list")
                text = (page.inner_text("body") or "").lower()
                if not any(w in text for w in ("wallet", "balance", "credit", "card", "payment", "płatność")):
                    return PurchaseResult("failed", detail="payment_methods_not_visible")
                if any(w in text for w in ("3-d secure", "3d secure", "verify your card")):
                    return PurchaseResult("needs_3ds", detail="bank authentication page")

                stage = "wallet"
                _dismiss_overlays(page)
                wallet_selected = _select_method(page, ("Wallet", "Balance"))
                if wallet_selected and not _site_wallet_available(page):
                    wallet_selected = False
                if wallet_selected:
                    if _stop_before_pay():
                        log_event("dry-run: wallet selected, stopped before pay")
                        return PurchaseResult("failed", detail="dry_run_wallet_selected")
                    _click_continue(page)
                    page.wait_for_timeout(2500)
                    if any(w in ((page.inner_text("body") or "").lower()) for w in ("3-d secure", "3d secure", "verify your card")):
                        return PurchaseResult("needs_3ds", detail="bank authentication page")
                    if _looks_paid(page):
                        return PurchaseResult("paid", detail="wallet")
                    pending = (page.inner_text("body") or "").lower()
                    if "/checkout" not in (page.url or "") or any(
                        w in pending for w in ("processing", "please wait", "do not close")
                    ):
                        return PurchaseResult("failed", detail="wallet_submitted_unconfirmed")

                # Production: wallet-only on non-Eneba stores. Dry-run may continue to card
                # with fake exp/CVC to verify the checkout UI without a successful charge.
                if _wallet_only() and not _stop_before_pay():
                    balance, needed = _wallet_balance_and_total(page)
                    log_event(f"wallet-only: no wallet method balance={balance} needed={needed}")
                    return PurchaseResult(
                        "failed",
                        detail="wallet_insufficient",
                        extra={"balance": balance or "0", "needed": needed or "?"},
                    )

                pan, exp, cvc = _resolve_card_secrets(pan, exp, cvc)
                if not pan:
                    return PurchaseResult("failed", detail="card_not_configured")
                if not _use_fake_card_secrets() and (not exp or not cvc):
                    return PurchaseResult("failed", detail="card_not_configured")
                if not _use_fake_card_secrets() and (not exp or not cvc):
                    return PurchaseResult("failed", detail="card_not_configured")

                stage = "card"
                if buyer.store_id == "instant_gaming" and "/payment" not in (page.url or "").lower():
                    _instant_gaming_to_payment(page)
                log_event("checkout card step url=" + ((page.url or "")[:120]))
                if not _select_card_for_store(page, buyer.store_id):
                    if _stop_before_pay():
                        return PurchaseResult("failed", detail="dry_run_card_method_not_found")
                    return PurchaseResult("failed", detail="card_method_not_found")

                if _stop_before_pay():
                    log_event("dry-run: card method selected, stopped before fill/submit")
                    total_rub = _read_checkout_total_rub(page)
                    extra = {"checkout_total_rub": total_rub} if total_rub is not None else {}
                    return PurchaseResult("failed", detail="dry_run_card_method_selected", extra=extra)

                page.wait_for_timeout(3500)
                card_name = (settings.FULFILLMENT_CARD_NAME or email or "").strip()
                filled = _fill_card(page, pan, exp, cvc, card_name)
                if not filled:
                    if _stop_before_pay():
                        return PurchaseResult("failed", detail="dry_run_card_fields_not_found")
                    return PurchaseResult("failed", detail="card_fields_not_found")

                page.wait_for_timeout(1500)
                if _stop_before_pay():
                    log_event("dry-run: submitting card with fake exp/cvc")
                    _submit_card_payment(page, buyer.store_id)
                    page.wait_for_timeout(5000)
                    text = (page.inner_text("body") or "").lower()
                    if any(w in text for w in ("3-d secure", "3d secure", "verify your card")):
                        return PurchaseResult("needs_3ds", detail="dry_run_3ds_blocked")
                    if _looks_paid(page):
                        return PurchaseResult("failed", detail="dry_run_card_unexpected_success")
                    if _payment_declined(page) or any(
                        w in text
                        for w in (
                            "declined",
                            "invalid",
                            "incorrect",
                            "failed",
                            "error",
                            "cvc",
                            "cvv",
                            "security code",
                        )
                    ):
                        return PurchaseResult("failed", detail="dry_run_card_declined_expected")
                    return PurchaseResult("failed", detail="dry_run_card_submitted")

                _submit_card_payment(page, buyer.store_id)
                page.wait_for_timeout(3000)
                text = (page.inner_text("body") or "").lower()
                if _on_3ds_page(page) or any(w in text for w in ("3-d secure", "3d secure", "verify your card")):
                    return PurchaseResult("needs_3ds", detail="3ds after card submit")
                if _looks_paid(page):
                    return PurchaseResult("paid", detail="card")
                return PurchaseResult("failed", detail="card_submitted_unconfirmed")
            except Exception as exc:
                log_event(f"checkout error store={buyer.store_id} stage={stage}: {type(exc).__name__}")
                return PurchaseResult("failed", detail=f"{stage}:{type(exc).__name__}")
            finally:
                keep = _keep_browser_open()
                if page is not None:
                    try:
                        page = _resolve_eneba_page(page)
                    except Exception:
                        pass
                if page is not None and not keep:
                    _hold_visible_checkout(page)
                if browser is not None and not keep:
                    browser.close()
                elif keep:
                    if page is not None and (
                        _email_dialog_open(page)
                        or _billing_dialog_open(page)
                        or _on_opay_hosted_page(page)
                        or _has_3ds(page)
                        or _opay_needs_otp(page)
                    ):
                        _hold_visible_checkout(page)
                    log_event("headed window left open")
    finally:
        _CHECKOUT_SEMAPHORE.release()
        release_store_checkout(store_slot)


_FEE_RE = re.compile(
    r"(?:vat|fee|tax)\s*([0-9]+(?:[.,][0-9]+)?)\s*%",
    re.I,
)
_FEE_ONLY_BILLING = (
    "does not affect the region",
    "billing country does not affect",
    "does not affect the activation",
    "does not change the region",
)


def billing_fee_percent(label: str) -> float:
    """Extra percent on a billing-country label. No percent means no extra fee."""
    match = _FEE_RE.search(label or "")
    if not match:
        return 0.0
    return float(match.group(1).replace(",", "."))


def lowest_fee_option(options: list[tuple[str, str]]) -> tuple[str, str, float] | None:
    """Pick (value, text, fee) with the lowest extra fee. ``options`` are (value, text)."""
    best: tuple[str, str, float] | None = None
    for value, text in options:
        if not value or not (text or "").strip():
            continue
        fee = billing_fee_percent(text)
        if best is None or fee < best[2]:
            best = (value, text.strip(), fee)
    return best


def _billing_country_is_fee_only(body: str) -> bool:
    low = (body or "").lower()
    return any(phrase in low for phrase in _FEE_ONLY_BILLING)


def _clear_cart(page) -> int:
    """Remove all line items on a cart/checkout page (best effort)."""
    removed = 0
    for _ in range(15):
        btns = page.locator(
            '[data-test="removeItemButton"], button[aria-label*="remove" i], '
            'button[aria-label*="delete" i], [data-test="removeItem"], '
            'a.delete-item, [class*="delete-item"], a[title*="delete" i], '
            'a[title*="remove" i], button[title*="delete" i], button[title*="remove" i]'
        )
        if btns.count() == 0:
            break
        b = btns.first
        try:
            b.scroll_into_view_if_needed(timeout=1500)
        except Exception:
            pass
        ok = False
        for method in ("force", "js"):
            try:
                if method == "force":
                    b.click(timeout=2000, force=True)
                else:
                    b.evaluate("el => el.click()")
                ok = True
                break
            except Exception:
                continue
        if not ok:
            break
        removed += 1
        page.wait_for_timeout(1000)
    return removed


def _nudge_scroll(page, delta_y: int = 500) -> None:
    try:
        page.mouse.wheel(0, delta_y)
        page.wait_for_timeout(350)
    except Exception:
        pass


def _scroll_scan_page(page, steps: int = 5) -> None:
    """Scroll the main page so below-the-fold cart / pay controls can be found."""
    for step in range(steps):
        _nudge_scroll(page, 450)
    for _ in range(2):
        _nudge_scroll(page, -500)


def _scroll_to_element(target) -> None:
    if target is None:
        return
    try:
        target.scroll_into_view_if_needed(timeout=4000)
    except Exception:
        try:
            target.evaluate(
                """(el) => el.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'})"""
            )
        except Exception:
            pass


def _listing_path_key(url: str) -> str:
    try:
        p = urlparse(url)
        host = (p.netloc or "").lower().removeprefix("www.")
        path = (p.path or "").rstrip("/").lower()
        return f"{host}{path}"
    except Exception:
        return (url or "").split("?")[0].lower()


def _listing_urls_match(wanted: str, href: str) -> bool:
    if not wanted or not href:
        return False
    w = _listing_path_key(wanted)
    h = _listing_path_key(href)
    if not w or not h:
        return wanted.split("?")[0] in href
    if w in h or h in w:
        return True
    wslug = w.split("/")[-1]
    hslug = h.split("/")[-1]
    return len(wslug) > 4 and (wslug in hslug or hslug in wslug)


def _is_cart_like_page(page, store_id: str) -> bool:
    u = (page.url or "").lower()
    if any(tok in u for tok in ("/cart", "shopping_cart", "cart.php", "checkout", "basket")):
        return True
    low = _body_text(page).lower()
    return any(
        phrase in low
        for phrase in (
            "shopping cart",
            "your cart",
            "my cart",
            "cart -",
            "view cart",
            "proceed to payment",
        )
    )


def _remove_one_unwanted_cart_row(page, product_url: str) -> bool:
    """Remove a single line that does not match the wanted listing (scroll to row first)."""
    try:
        removed = page.evaluate(
            """(wantedHref) => {
              const norm = (u) => {
                try {
                  const p = new URL(u, window.location.origin);
                  const host = (p.hostname || '').replace(/^www\\./, '').toLowerCase();
                  const path = (p.pathname || '').replace(/\\/$/, '').toLowerCase();
                  return host + path;
                } catch (e) {
                  return (u || '').toLowerCase().split('?')[0];
                }
              };
              const want = norm(wantedHref);
              const tail = want.slice(-56);
              const visible = (el) => {
                const box = el.getBoundingClientRect();
                return box.width > 2 && box.height > 2;
              };
              const rows = [
                ...document.querySelectorAll(
                  'tr, [class*="cart-item"], [class*="line-item"], [class*="CartItem"], li.item, .cart-content .item, .cart-row'
                ),
              ].filter(visible);
              for (const row of rows) {
                const links = [...row.querySelectorAll('a[href]')];
                const hit = links.some((a) => {
                  const h = norm(a.href || '');
                  return tail && h && (h.includes(tail.slice(-40)) || tail.includes(h.slice(-40)));
                });
                if (hit) continue;
                const text = (row.innerText || '').trim();
                if (!text || text.length < 3) continue;
                const rm = row.querySelector(
                  'button[aria-label*="remove" i], button[aria-label*="delete" i], '
                  + '[data-test="removeItemButton"], [data-test="removeItem"], '
                  + 'a[href*="delete"], a[href*="remove"], input[name*="delete"], .cancel, .remove, '
                  + '.delete-item, a[title*="delete" i], a[title*="remove" i]'
                );
                if (!rm) continue;
                rm.scrollIntoView({block: 'center'});
                rm.click();
                return true;
              }
              return false;
            }""",
            product_url,
        )
    except Exception:
        return False
    return bool(removed)


def _reconcile_cart_lines(page, store_id: str, product_url: str, quantity: int) -> bool:
    """On cart/checkout: drop other products and set qty for the wanted listing."""
    if not _is_cart_like_page(page, store_id):
        return True
    target = max(1, int(quantity or 1))
    _scroll_scan_page(page)
    for _ in range(20):
        if not _remove_one_unwanted_cart_row(page, product_url):
            break
        page.wait_for_timeout(900)
        _nudge_scroll(page, 200)
    _scroll_scan_page(page)
    if store_id == "eneba":
        page = _resolve_eneba_page(page)
        return _eneba_force_quantity(page, target)
    if not _force_page_quantity(page, target):
        return False
    _scroll_scan_page(page)
    log_event(f"cart reconciled store={store_id} qty={target}")
    return True


def _page_access_blocked(page) -> bool:
    low = _body_text(page).lower()
    return any(
        phrase in low
        for phrase in (
            "sorry, you have been blocked",
            "you have been blocked",
            "you are unable to access",
            "just a moment",
            "performing security verification",
            "access denied",
            "you don't have permission to access",
            "attention required! | cloudflare",
        )
    )


def _wait_past_bot_wall(page, timeout_s: float = 80.0) -> bool:
    """Cloudflare 'verify you are human' wall: STOP driving the browser so a human
    can solve it. Cloudflare rejects while automation keeps polling, so we idle in
    quiet windows (no CDP reads at all) and only re-check occasionally."""
    if not _page_access_blocked(page):
        return True
    quiet = float(os.environ.get("SUPPLY_BOT_WALL_WAIT_SEC", "20"))
    log_event(f"bot wall detected — pausing automation ~{quiet:g}s for manual verify")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        time.sleep(quiet)  # no browser activity while the human solves
        if not _page_access_blocked(page):
            log_event("bot wall cleared")
            return True
    return not _page_access_blocked(page)


def _listing_out_of_stock(page, store_id: str) -> bool:
    """Product-level stock check; avoid footer/legal 'unavailable' false positives."""
    body = (page.inner_text("body") or "")[:5000].lower()
    if store_id == "instant_gaming":
        return "out of stock" in body or "sold out" in body
    if any(w in body for w in ("out of stock", "sold out", "нет в наличии")):
        return True
    if store_id not in ("instant_gaming",) and "unavailable" in body:
        return True
    return False


def _find_buy_button(page, buyer: BaseShopBuyer):
    label = None
    target = None
    for _ in range(8):
        for cand in buyer.buy_button_texts:
            target = _visible_first(page.get_by_role("button", name=cand))
            if target is None:
                target = _visible_first(page.get_by_role("link", name=cand))
            if target is not None:
                label = cand
                break
        if target is not None:
            break
        page.mouse.wheel(0, 500)
        page.wait_for_timeout(700)
    if target is None and buyer.store_id == "instant_gaming":
        target = _visible_first(page.locator("a.button.addtocart, a.addtocart"))
        if target is not None:
            label = "Add to cart"
    if target is None and buyer.store_id == "cdkeys":
        target = _visible_first(page.locator("button.add-to-cart, #add-to-cart, .add-to-cart"))
        if target is not None:
            label = "Add To Cart"
    if target is None and buyer.store_id == "gamivo":
        target = _visible_first(
            page.locator(
                '[data-test="purchase-button"], [data-test="add-to-cart"], '
                'button[data-testid*="cart" i], a[data-testid*="cart" i]'
            )
        )
        if target is not None:
            label = "Add to cart"
    if target is None and buyer.store_id == "g2a":
        target = _visible_first(
            page.locator(
                'button[data-locator="buy-now"], button[data-locator="add-to-cart"], '
                '[data-locator="btn-add-to-cart"]'
            )
        )
        if target is not None:
            label = "Add to cart"
    if target is None and buyer.store_id in ("k4g", "driffle", "loaded", "electronicfirst"):
        target = _visible_first(
            page.locator(
                '[data-test*="add-to-cart" i], button[class*="add-to-cart" i], '
                'button[class*="addtocart" i], .product-form button[type="submit"]'
            )
        )
        if target is not None:
            label = "Add to cart"
    if target is None and buyer.store_id == "loaded":
        for _ in range(6):
            target = _visible_first(page.locator("button:has-text('Add to Cart')"))
            if target is None:
                target = _visible_first(page.get_by_role("button", name="Add to Cart"))
            if target is not None:
                break
            page.mouse.wheel(0, 550)
            page.wait_for_timeout(450)
        if target is not None:
            label = "Add to Cart"
    if target is None and buyer.store_id == "driffle":
        target = _visible_first(
            page.locator("button:has-text('Add to cart'), button:has-text('Add to Cart')")
        )
        if target is not None:
            label = "Add to cart"
    if target is None and buyer.store_id == "playasia":
        target = _visible_first(page.locator("#btn_cart, a#add_to_cart, button#btn_cart"))
        if target is not None:
            label = "Add to Cart"
    if target is None and buyer.store_id == "nuuvem":
        for _ in range(8):
            target = _visible_first(page.locator("button:has-text('Comprar'), a:has-text('Comprar')"))
            if target is None:
                target = _visible_first(page.locator("[data-product-action], .product-buy-button"))
            if target is not None:
                label = "Comprar"
                break
            page.mouse.wheel(0, 500)
            page.wait_for_timeout(400)
    if target is None and buyer.store_id == "k4g":
        target = _visible_first(page.locator("button:has-text('Add to cart')"))
        if target is not None:
            label = "Add to cart"
    if target is None and buyer.store_id == "gameflip":
        for _ in range(8):
            target = _visible_first(
                page.locator(
                    'button:has-text("Buy Now"), a:has-text("Buy Now"), '
                    '[class*="buy-now" i], button[class*="purchase" i]'
                )
            )
            if target is not None:
                label = "Buy Now"
                break
            page.mouse.wheel(0, 500)
            page.wait_for_timeout(400)
    if target is None and buyer.store_id == "recharge":
        target = _visible_first(page.locator("button[type='submit'], [data-testid*='cta']"))
        if target is not None:
            label = "Buy now"
    return target, label


def _recharge_pick_denomination(page) -> bool:
    """Gift-card product page: pick the lowest EUR denomination before Buy now."""
    _scroll_scan_page(page)
    try:
        picked = page.evaluate(
            """() => {
              const visible = (el) => {
                const box = el.getBoundingClientRect();
                return box.width > 2 && box.height > 2;
              };
              const tiles = [...document.querySelectorAll("button, [role='button']")].filter(visible);
              const options = [];
              for (const el of tiles) {
                const t = (el.innerText || "").replace(/\\s+/g, " ").trim();
                const m = t.match(/^(\\d+)\\s*EUR\\b/i);
                if (!m) continue;
                options.push({ eur: parseInt(m[1], 10), el });
              }
              options.sort((a, b) => a.eur - b.eur);
              if (!options.length) return null;
              options[0].el.scrollIntoView({ block: "center" });
              options[0].el.click();
              return options[0].eur;
            }"""
        )
    except Exception:
        return False
    if picked:
        log_event(f"recharge denomination eur={picked}")
        page.wait_for_timeout(900)
        return True
    return False


def _click_recharge_buy_now(page) -> bool:
    for _ in range(8):
        loc = page.locator("button").filter(has_text=re.compile(r"buy now", re.I))
        target = _visible_first(loc)
        if target is not None and _safe_click(target):
            page.wait_for_timeout(2500)
            log_event("recharge buy now clicked")
            return True
        _nudge_scroll(page, 450)
    return False


def _click_named(page, labels: tuple[str, ...], roles: tuple[str, ...] = ("button", "link")) -> bool:
    for pass_no in range(6):
        if pass_no:
            _nudge_scroll(page, 480)
        for label in labels:
            for role in roles:
                target = _visible_first(page.get_by_role(role, name=label))
                if target is not None and _safe_click(target):
                    page.wait_for_timeout(1200)
                    return True
            if _js_click_label(page, label):
                page.wait_for_timeout(1200)
                return True
    return False


def _instant_gaming_to_payment(page) -> None:
    url = (page.url or "").lower()
    if "/payment" in url:
        return
    if "/cart" not in url:
        if not _click_named(page, ("Go to cart", "Go to cart (1)")):
            page.goto("https://www.instant-gaming.com/en/cart/", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)
    if "/payment" not in (page.url or "").lower():
        _click_named(page, ("Next", "Pay", "Proceed to checkout", "Checkout"))
    page.wait_for_timeout(1500)


def _try_login_oscommerce(page, email: str, password: str) -> bool:
    email_box = _visible_first(page.locator("input[name='email_address']"))
    if email_box is None:
        return False
    try:
        email_box.fill(email)
    except Exception:
        return False
    pass_box = _visible_first(page.locator("input[type='password']"))
    if pass_box is None:
        return False
    pass_box.fill(password)
    login_btn = _visible_first(page.get_by_role("button", name="LOGIN"))
    if login_btn is None:
        login_btn = _visible_first(page.locator("input[type='submit'][value*='LOGIN' i], button:has-text('LOGIN')"))
    if login_btn is None:
        page.keyboard.press("Enter")
    else:
        _safe_click(login_btn)
    page.wait_for_timeout(3500)
    return True


def _mmoga_to_payment(page, email: str, password: str) -> None:
    low_url = (page.url or "").lower()
    if "shopping_cart" in low_url:
        _click_named(page, ("checkout", "Checkout"))
        page.wait_for_timeout(2500)
    if "login.php" in (page.url or "").lower() and email and password:
        _try_login_oscommerce(page, email, password)
        page.wait_for_timeout(2000)
    if "checkout" in (page.url or "").lower():
        _click_named(page, ("Continue", "Next", "Proceed", "Weiter", "Checkout"))
        page.wait_for_timeout(1500)


def _cdkeys_to_payment(page) -> None:
    low_url = (page.url or "").lower()
    if "checkout.php" in low_url:
        return
    if "cart.php" not in low_url:
        if not _click_named(page, ("VIEW CART", "View Cart", "View cart")):
            page.goto("https://www.cjs-cdkeys.com/cart.php", wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)
    _click_named(
        page,
        ("PROCEED TO PAYMENT", "Proceed to payment", "Checkout", "Checkout →"),
    )
    page.wait_for_timeout(2000)


def _generic_forward_to_checkout(page, buyer: BaseShopBuyer) -> None:
    _scroll_scan_page(page)
    low = (page.url or "").lower()
    if "payment" in low:
        return
    if "checkout" in low and "/cart" not in low:
        _click_named(page, ("Continue", "Go to payment", "Payment", "Next"))
        return
    _click_named(
        page,
        ("View cart", "View Cart", "Go to cart", "My basket", "My cart", "Cart", "Basket"),
    )
    page.wait_for_timeout(2000)
    cart_url = getattr(buyer, "cart_url", None)
    if cart_url and "cart" not in (page.url or "").lower():
        try:
            page.goto(cart_url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2500)
            _dismiss_overlays(page)
        except Exception:
            pass
    _scroll_scan_page(page)
    _click_named(
        page,
        (
            "Checkout",
            "Proceed to checkout",
            "Continue to checkout",
            "Go to checkout",
            "Secure checkout",
            "Pay securely",
            "Continue",
        ),
    )
    page.wait_for_timeout(2000)


def _is_paypal_page(page) -> bool:
    return "paypal.com" in (page.url or "").lower()


def _post_buy_navigate(page, buyer: BaseShopBuyer, email: str, password: str) -> None:
    sid = buyer.store_id
    if sid == "instant_gaming":
        _instant_gaming_to_payment(page)
        return
    if sid == "mmoga":
        _mmoga_to_payment(page, email, password)
        return
    if sid == "cdkeys":
        _cdkeys_to_payment(page)
        return
    if sid in ("gamivo", "g2a"):
        page.wait_for_timeout(2000)
        _click_named(page, ("Checkout", "Go to checkout", "Proceed to checkout", "Continue"))
        page.wait_for_timeout(1500)
        return
    if sid in _GENERIC_CHECKOUT_STORES:
        _generic_forward_to_checkout(page, buyer)
        return
    try:
        page.wait_for_url(re.compile(r"checkout", re.I), timeout=15000)
    except Exception:
        page.wait_for_timeout(2000)


def _reach_payment(page, store_id: str = "") -> None:
    if store_id == "instant_gaming" and "/cart" in (page.url or "").lower():
        _instant_gaming_to_payment(page)
    if store_id == "eneba" and _is_eneba_product_listing_url(page.url or ""):
        return
    if "/checkout" in (page.url or ""):
        if store_id == "eneba":
            _dismiss_overlays(page)
            return
        # Multi-step checkouts (e.g. Recharge: email -> address -> payment):
        # fill each step and click Continue until the card fields appear.
        for _ in range(5):
            _dismiss_overlays(page)
            if not _billing_form_visible(page):
                break
            edit = _visible_first(page.get_by_text("Edit billing details", exact=False))
            if edit is not None:
                _safe_click(edit)
                page.wait_for_timeout(500)
            _fill_billing_address(page)
            if _visible_first(
                page.locator(
                    "input[autocomplete='cc-number'], input[name*='cardnumber'], input[name*='card-number']"
                )
            ):
                break
            if not _click_named(page, ("Continue", "Next", "Proceed", "Go to payment")):
                break
            page.wait_for_timeout(2000)
        return
    for _ in range(3):
        text = page.inner_text("body") or ""
        low = text.lower()
        if "billing" in low or "payment method" in low:
            _fill_billing_address(page)
            if not _billing_country_is_fee_only(text):
                _select_env_billing_country(page)
            _select_lowest_fee_billing_country(page, text)
            return
        if _click_named(page, ("Checkout", "Continue", "Go to payment", "Proceed to payment")):
            continue
        return


def _fill_first(page, selectors: tuple[str, ...], value: str) -> None:
    if not (value or "").strip():
        return
    for _ in range(5):
        for sel in selectors:
            target = _visible_first(page.locator(sel))
            if target is not None:
                _scroll_to_element(target)
                target.fill(value)
                return
        _nudge_scroll(page, 400)


def _fill_billing_address(page) -> None:
    """Fill whichever billing fields the shop shows. Empty env values are skipped."""
    name = settings.FULFILLMENT_BILLING_NAME or settings.FULFILLMENT_CARD_NAME
    email = settings.FULFILLMENT_BILLING_EMAIL or settings.SUPPLY_LOGIN_EMAIL
    _fill_first(
        page,
        ("input[autocomplete='name']", "input[name='fullname']", "input[name='full_name']", "input[placeholder*='Full name' i]"),
        name,
    )
    parts = (name or "").split()
    first = parts[0] if parts else ""
    last = " ".join(parts[1:]) if len(parts) > 1 else first
    _fill_first(
        page,
        ("input[autocomplete='given-name']", "input[name='firstName']", "input[name='first_name']", "input[placeholder*='First name' i]"),
        first,
    )
    _fill_first(
        page,
        ("input[autocomplete='family-name']", "input[name='lastName']", "input[name='last_name']", "input[placeholder*='Last name' i]"),
        last,
    )
    _fill_first(
        page,
        ("input[autocomplete='street-number']", "input[name='houseNumber']", "input[name='house_number']", "input[placeholder*='House number' i]"),
        settings.FULFILLMENT_BILLING_ADDRESS_2,
    )
    _fill_first(
        page,
        ("input[autocomplete='organization']", "input[name='organization']", "input[name='company']"),
        settings.FULFILLMENT_BILLING_ORGANIZATION,
    )
    _fill_first(
        page,
        ("input[autocomplete='address-line1']", "input[name='address']", "input[name='street']", "input[placeholder*='Address' i]"),
        settings.FULFILLMENT_BILLING_ADDRESS_1,
    )
    _fill_first(
        page,
        ("input[autocomplete='address-line2']", "input[name='address2']", "input[name='address_2']"),
        settings.FULFILLMENT_BILLING_ADDRESS_2,
    )
    _fill_first(
        page,
        ("input[autocomplete='address-level3']", "input[name='suburb']"),
        settings.FULFILLMENT_BILLING_SUBURB,
    )
    _fill_first(
        page,
        ("input[autocomplete='address-level2']", "input[name='city']", "input[placeholder*='City' i]"),
        settings.FULFILLMENT_BILLING_CITY,
    )
    _fill_first(
        page,
        ("input[autocomplete='address-level1']", "input[name='state']", "input[name='region']"),
        settings.FULFILLMENT_BILLING_STATE,
    )
    _fill_first(
        page,
        (
            "input[autocomplete='postal-code']",
            "input[name='zip']",
            "input[name='postal']",
            "input[name='postcode']",
            "input[name='postalCode']",
            "input[name='postal_code']",
        ),
        settings.FULFILLMENT_BILLING_POSTAL_CODE,
    )
    _fill_first(
        page,
        ("input[autocomplete='tel']", "input[type='tel']", "input[name='phone']"),
        settings.FULFILLMENT_BILLING_PHONE,
    )
    _fill_first(
        page,
        ("input[autocomplete='email']", "input[type='email']", "input[name='email']"),
        email,
    )
    _select_country_combobox(page)
    log_event("billing address fields filled from env")


def _select_country_combobox(page) -> None:
    """Pick the billing country in a React-Aria combobox (e.g. Recharge address step)."""
    country = (settings.FULFILLMENT_BILLING_COUNTRY or "").strip()
    if not country:
        return
    combo = _visible_first(page.locator("input[role='combobox']"))
    if combo is None:
        return
    try:
        combo.click()
        page.wait_for_timeout(500)
        opt = page.get_by_role("option", name=re.compile(re.escape(country), re.I))
        if opt.count() and opt.first.is_visible():
            opt.first.click()
            page.wait_for_timeout(500)
            return
        combo.fill(country)
        page.wait_for_timeout(700)
        opt = page.get_by_role("option", name=re.compile(re.escape(country), re.I))
        if opt.count():
            opt.first.click()
            page.wait_for_timeout(500)
    except Exception:
        pass


def _select_env_billing_country(page) -> None:
    country = (settings.FULFILLMENT_BILLING_COUNTRY or "").strip()
    if not country:
        return
    page.evaluate(
        """(country) => {
          const want = country.toLowerCase();
          for (const sel of document.querySelectorAll("select")) {
            const blob = ((sel.name || "") + " " + (sel.id || "") + " " + (sel.getAttribute("aria-label") || "")).toLowerCase();
            const near = ((sel.closest("form, section, div") || {}).innerText || "").slice(0, 400).toLowerCase();
            const billing = /billing|country|pays/.test(blob) || /billing address|billing country/.test(near);
            const regionLock = /activation region|product region|key region/.test(blob);
            if (!billing || regionLock) continue;
            const opt = [...sel.options].find(o => (o.textContent || "").toLowerCase().includes(want));
            if (!opt) continue;
            sel.value = opt.value;
            sel.dispatchEvent(new Event("change", {bubbles: true}));
            return true;
          }
          return false;
        }""",
        country,
    )


def _select_lowest_fee_billing_country(page, body: str) -> None:
    """Use the billing country with the lowest VAT or fee.

    Only when the page says that choice does not change the product region.
    """
    if not _billing_country_is_fee_only(body):
        return
    groups = page.evaluate(
        """() => {
          const selects = [...document.querySelectorAll("select")];
          return selects.map((sel) => {
            const blob = ((sel.name || "") + " " + (sel.id || "") + " " + (sel.getAttribute("aria-label") || "")).toLowerCase();
            const near = ((sel.closest("form, section, div") || {}).innerText || "").slice(0, 500).toLowerCase();
            const billing = /billing|country|pays/.test(blob) || /billing address|billing country/.test(near);
            const regionLock = /activation region|product region|key region/.test(blob);
            return {
              billing: billing && !regionLock,
              options: [...sel.options].filter(opt => !opt.disabled && opt.value).map(opt => [opt.value, (opt.textContent || "").trim()])
            };
          });
        }"""
    )
    chosen = None
    chosen_index = None
    for index, group in enumerate(groups or []):
        if not group.get("billing"):
            continue
        pick = lowest_fee_option([(v, t) for v, t in group.get("options") or []])
        if pick and (chosen is None or pick[2] < chosen[2]):
            chosen = pick
            chosen_index = index
    if chosen is None or chosen_index is None:
        return
    page.locator("select").nth(chosen_index).select_option(value=chosen[0])
    log_event(
        f"billing country {chosen[1]} extra_fee_percent={chosen[2]}"
    )
    page.wait_for_timeout(1000)


def _visible_first(loc):
    try:
        count = loc.count()
    except Exception:
        return None
    for i in range(min(count, 6)):
        item = loc.nth(i)
        try:
            if item.is_visible():
                return item
        except Exception:
            continue
    return None


def _safe_click(target) -> bool:
    _scroll_to_element(target)
    try:
        target.click(timeout=4000)
        return True
    except Exception:
        try:
            target.click(timeout=2000, force=True)
            return True
        except Exception:
            return False


def _js_click_label(page, label: str) -> bool:
    return bool(
        page.evaluate(
            """(label) => {
              const norm = (s) => (s || '').replace(/\\s+/g, ' ').trim().toLowerCase();
              const want = norm(label);
              const el = [...document.querySelectorAll('button,a')].find(
                (node) => norm(node.innerText) === want
              );
              if (!el) return false;
              el.click();
              return true;
            }""",
            label,
        )
    )


def _dismiss_overlays(page) -> None:
    for label in (
        "Accept all",
        "Accept cookies",
        "Accept",
        "I agree",
        "Allow all",
        "Got it",
        "Agree",
    ):
        target = _visible_first(page.get_by_role("button", name=label))
        if target is not None and _safe_click(target):
            page.wait_for_timeout(400)
            return
        if _js_click_label(page, label):
            page.wait_for_timeout(400)
            return


def _try_login(page, email: str, password: str, return_url: str = "", store_id: str = "") -> None:
    try:
        if store_id in ("mmoga", "cdkeys") and "login" in (page.url or "").lower():
            if _try_login_oscommerce(page, email, password):
                if return_url and return_url.split("?")[0] not in (page.url or ""):
                    page.goto(return_url, wait_until="domcontentloaded", timeout=60000)
                return
        for sel in (
            "a[href*='login']",
            "a[href*='sign-in']",
            "button:has-text('Log in')",
            "button:has-text('Sign in')",
            "button:has-text('Zaloguj się')",
        ):
            target = _visible_first(page.locator(sel))
            if target is None:
                continue
            try:
                target.click(timeout=4000)
                break
            except Exception:
                continue
        email_box = _visible_first(
            page.locator(
                "input[type='email'], input[name='email'], input[name='username'], "
                "input[placeholder*='e-mail' i], input[placeholder*='email' i]"
            )
        )
        if email_box is not None:
            email_box.fill(email)
        pass_box = _visible_first(page.locator("input[type='password']"))
        if pass_box is not None:
            pass_box.fill(password)
            page.keyboard.press("Enter")
            page.wait_for_timeout(2000)
        elif email_box is not None:
            # Email-first flow (e.g. Kinguin): submit email, then fill the
            # password field that appears on the next step.
            page.keyboard.press("Enter")
            page.wait_for_timeout(2500)
            pass_box = _visible_first(page.locator("input[type='password']"))
            if pass_box is not None:
                pass_box.fill(password)
                page.keyboard.press("Enter")
                page.wait_for_timeout(2000)
        if return_url and return_url.split("?")[0] not in (page.url or ""):
            page.goto(return_url, wait_until="domcontentloaded", timeout=60000)
    except Exception:
        log_event("login step skipped")


def _needs_login(page, store_id: str = "") -> bool:
    url = (page.url or "").lower()
    body = _body_text(page).lower()
    if _visible_first(page.locator("input[type='password']")) is not None:
        return True
    if "/login" in url or "login.php" in url:
        return True
    if "payment method" in body or "payment methods" in body:
        if store_id in ("cdkeys", "instant_gaming", "g2a", "gamivo") or "checkout" in url:
            return False
    if "checkout.php" in url and any(w in body for w in ("paypal", "card", "payment")):
        return False
    if store_id in ("cdkeys", "instant_gaming"):
        return False
    for label in ("Log in", "Sign in", "Zaloguj się", "Login", "Anmelden", "Iniciar sesión"):
        for role in ("button", "link"):
            try:
                if _visible_first(page.get_by_role(role, name=label)) is not None:
                    return True
            except Exception:
                continue
    return False


_ENEBA_POSTCODE = "84101"
_ENEBA_STATE = "Utah"
_ENEBA_CITY = "Salt Lake City"
_ENEBA_COUNTRY = "United States of America"
_3DS_MARKERS = (
    "3-d secure",
    "3d secure",
    "3dsecure",
    "verify your card",
    "visa secure",
    "mastercard securecode",
    "securecode",
    "verified by visa",
    "card authentication",
    "one-time password",
    "verification code",
    "sms code",
    "6-digit code",
)


def _body_text(page) -> str:
    try:
        return page.inner_text("body") or ""
    except Exception:
        return ""


def _redact_note(text: str) -> str:
    cleaned = re.sub(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", "[email]", text or "", flags=re.I)
    cleaned = re.sub(r"\d{3,}", "#", cleaned)
    return cleaned[:400]


def _visible_labels(page) -> str:
    try:
        labels = page.evaluate(
            """() => {
              const out = [];
              for (const el of document.querySelectorAll("label, h1, h2")) {
                const box = el.getBoundingClientRect();
                if (box.width < 2 || box.height < 2) continue;
                const text = (el.innerText || "").replace(/\\s+/g, " ").trim();
                if (!text || text.length > 80) continue;
                out.push(text);
              }
              return out.slice(0, 24);
            }"""
        )
    except Exception:
        return ""
    return _redact_note(" | ".join(labels or []))


def _has_3ds(page) -> bool:
    parts = [_body_text(page).lower()]
    for frame in page.frames:
        if frame == page.main_frame:
            continue
        try:
            parts.append((frame.inner_text("body") or "").lower())
        except Exception:
            continue
    blob = re.sub(r"\s+", " ", "\n".join(parts))
    return any(marker in blob for marker in _3DS_MARKERS)


def _wait_for_3ds_approval(page, timeout_s: int = 300) -> bool:
    """Poll while the bank 3-D Secure page waits for an app/push approval."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        page = _resolve_eneba_page(page)
        if _eneba_paid(page) or _eneba_processing(page) or _page_is_eneba_reveal(page):
            return True
        page.wait_for_timeout(3000)
    return False


def _eneba_paid(page) -> bool:
    if _looks_paid(page):
        return True
    text = _body_text(page).lower()
    return any(
        phrase in text
        for phrase in ("thank you for your purchase", "payment accepted", "purchase complete", "payment successful")
    )


def _payment_declined(page) -> bool:
    text = _body_text(page).lower()
    return any(phrase in text for phrase in ("card was declined", "payment declined", "payment failed", "insufficient funds"))


def _email_modal_scope(page):
    dialog = page.locator(".ReactModal__Content").filter(
        has_text=re.compile(r"email address required", re.I)
    )
    try:
        if dialog.count() and dialog.first.is_visible():
            return dialog.first
    except Exception:
        pass
    return None


def _find_modal_email_input(scope) -> object | None:
    """Eneba product-email modal: prefer input#email in the React modal."""
    for selector in (
        "#email",
        "input#email",
        "input[type='email']",
        "input[name*='email' i]",
        "input[placeholder*='email' i]",
        "input[autocomplete='email']",
        "input[type='text']",
        "input:not([type])",
    ):
        box = _visible_first(scope.locator(selector))
        if box is not None:
            return box
    try:
        count = scope.locator("input").count()
    except Exception:
        return None
    visible: list = []
    for index in range(min(count, 16)):
        item = scope.locator("input").nth(index)
        try:
            if not item.is_visible():
                continue
            itype = (item.get_attribute("type") or "text").strip().lower()
            if itype in ("hidden", "checkbox", "radio", "submit", "button", "file"):
                continue
            visible.append(item)
        except Exception:
            continue
    if not visible:
        return None
    if len(visible) == 1:
        return visible[0]
    for item in visible:
        try:
            if not (item.input_value() or "").strip():
                return item
        except Exception:
            continue
    return visible[0]


def _email_dialog_open(page) -> bool:
    if _email_modal_scope(page) is not None:
        return True
    if "email address required" in _body_text(page).lower():
        return True
    return False


def _handle_post_continue_email(page, timeout_ms: int = 30000) -> bool:
    """Eneba shows the product-email ReactModal after payment Continue, not before."""
    deadline = time.monotonic() + timeout_ms / 1000.0
    confirmed = False
    while time.monotonic() < deadline:
        page = _resolve_eneba_page(page)
        if _email_dialog_open(page):
            if _confirm_email_dialog(page):
                confirmed = True
                if not _email_dialog_open(page):
                    return True
            page.wait_for_timeout(500)
            continue
        if confirmed:
            return True
        if _on_opay_hosted_page(page) or _eneba_processing(page):
            return True
        page.wait_for_timeout(400)
    page = _resolve_eneba_page(page)
    if _email_dialog_open(page):
        return _confirm_email_dialog(page)
    return True


def _confirm_email_dialog(page) -> bool:
    """Confirm the product-email dialog. The address is not written to the log."""
    expected = _eneba_delivery_email()
    scope = _email_modal_scope(page)
    if scope is None:
        if not _email_dialog_open(page):
            return False
        scope = page
    else:
        try:
            scope.wait_for(state="visible", timeout=12000)
        except Exception:
            if not _email_dialog_open(page):
                return False
    first, last, nin = _eneba_checkout_identity()
    labels = _visible_label_texts(page)
    identity_specs: list[dict] = []
    if first:
        identity_specs.append(
            {"labels": ("Name", "First name"), "value": first, "scope": scope},
        )
    if last:
        identity_specs.append(
            {
                "labels": ("Surname", "Last name", "Last Name"),
                "value": last,
                "scope": scope,
                "required_prefixes": ("surname", "last name"),
            },
        )
    if _label_present(labels, ("nin", "national identification")):
        if len(nin) != 11:
            log_event("eneba nin required but not configured")
            return False
        identity_specs.append(
            {
                "labels": ("NIN (National Identification Number)", "NIN", "National Identification Number"),
                "value": nin,
                "scope": scope,
                "required_prefixes": ("nin", "national identification"),
                "fallback_locators": (
                    scope.locator("input[name*='nin' i]"),
                    scope.locator("input[id*='nin' i]"),
                    scope.locator("input[placeholder*='nin' i]"),
                    page.locator("input[name*='nin' i]"),
                    page.locator("input[maxlength='11']"),
                ),
            },
        )
    # Name/Surname/NIN live on the payment form behind the "Email address
    # required" modal, not inside it. Against a dedicated modal scope they are
    # invisible, so filling them there fails and used to abort before the email
    # was ever typed. Re-check them only against the whole-page fallback, and
    # never let them block the email this dialog exists to collect.
    if identity_specs and scope is page:
        if not _fill_missing_labeled_fields(page, identity_specs):
            if _label_present(labels, ("nin", "national identification")):
                log_event("eneba nin field not filled")
            return False
    box = _find_modal_email_input(scope)
    if box is None:
        box = _visible_first(scope.locator("#email"))
    if box is None:
        log_event("eneba email dialog input not found")
        return False
    if not _ensure_input_value(box, expected):
        return False
    clicked = False
    for target in (
        _visible_first(scope.locator("button.pr0yIU[type='submit']")),
        _visible_first(scope.locator("button[type='submit']").filter(has_text=re.compile(r"continue", re.I))),
    ):
        if target is not None and _safe_click(target):
            clicked = True
            break
    if not clicked:
        for name in ("Continue", "Confirm"):
            target = _visible_first(scope.get_by_role("button", name=re.compile(rf"^{re.escape(name)}$", re.I)))
            if target is None:
                target = _visible_first(scope.locator("button").filter(has_text=re.compile(name, re.I)))
            if target is not None and _safe_click(target):
                clicked = True
                break
    if not clicked:
        return False
    log_event("eneba email field was confirmed")
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        page = _resolve_eneba_page(page)
        if not _email_dialog_open(page):
            return True
        page.wait_for_timeout(400)
    return not _email_dialog_open(page)


_ENEBA_CARD_PAYMENT_SELECTORS = (
    "#payment-payrails_card_us",
    "#payment-payrails_card",
    "[id^='payment-'][id*='card' i]",
)


def _eneba_card_is_selected(page) -> bool:
    selected = (_eneba_selected_payment_id(page) or "").lower()
    if selected:
        if "paypal" in selected or "opay" in selected or "wallet" in selected:
            return False
        if "card" in selected or "payrails" in selected:
            return True
    try:
        for css in _ENEBA_CARD_PAYMENT_SELECTORS:
            root = page.locator(css).first
            if not root.count():
                continue
            radio = root.locator("input[type='radio']").first
            if radio.count() and radio.is_checked():
                return True
            for attr in ("aria-pressed", "aria-selected", "aria-checked", "aria-expanded"):
                if (root.get_attribute(attr) or "").lower() == "true":
                    return True
    except Exception:
        pass
    return False


def _select_eneba_card(page) -> bool:
    """Select the credit-card method. Wallet and Google Pay are left alone."""
    page = _resolve_eneba_page(page)
    _dismiss_overlays(page)
    if _eneba_card_is_selected(page):
        return True
    if not _wait_for_eneba_payment_methods(page, timeout_ms=25000):
        log_event("eneba card payment methods not visible")
    for attempt in range(4):
        for css in _ENEBA_CARD_PAYMENT_SELECTORS:
            try:
                radio = page.locator(f"{css} input[type='radio']").first
                if radio.count() and radio.is_visible():
                    radio.click(timeout=4000)
                    page.wait_for_timeout(700)
                    if _eneba_card_is_selected(page):
                        log_event("eneba card selected via radio " + css)
                        return True
            except Exception:
                pass
            try:
                root = page.locator(css).first
                if root.count() and root.is_visible():
                    root.click(timeout=4000)
                    page.wait_for_timeout(700)
                    if _eneba_card_is_selected(page):
                        log_event("eneba card selected via " + css)
                        return True
            except Exception:
                pass
        try:
            role = page.get_by_role("radio", name=re.compile(r"credit.*debit\s*card|debit\s*/\s*credit", re.I))
            target = _visible_first(role)
            if target is not None:
                target.click(timeout=4000)
                page.wait_for_timeout(700)
                if _eneba_card_is_selected(page):
                    log_event("eneba card selected via role radio")
                    return True
        except Exception:
            pass
        target = _visible_first(page.get_by_text("Credit or debit card", exact=False))
        if target is not None:
            _safe_click(target)
            page.wait_for_timeout(700)
            if _eneba_card_is_selected(page):
                log_event("eneba card selected via label")
                return True
        page.wait_for_timeout(500)
    return _eneba_card_is_selected(page)


def _eneba_prepare_card_payment_for_price(page, want_qty: int = 1) -> bool:
    """Cart → payment: click card payment only (FULFILLMENT_PAYMENT_METHOD=card), read totals — no card fill."""
    page = _resolve_eneba_page(page)
    _dismiss_overlays(page)
    if _eneba_on_cart_step(page):
        if not _eneba_force_quantity(page, want_qty):
            log_event("eneba price probe quantity failed")
            return False
        if not _fill_eneba_cart_email(page):
            log_event("eneba price probe cart email failed")
            return False
        if not _click_proceed_to_checkout(page):
            log_event("eneba price probe proceed failed")
            return False
        for _ in range(24):
            page = _resolve_eneba_page(page)
            if not _eneba_on_cart_step(page):
                break
            page.wait_for_timeout(500)
        if _eneba_on_cart_step(page):
            log_event("eneba price probe still on cart")
            return False
    page = _resolve_eneba_page(page)
    if _email_dialog_open(page):
        if not _confirm_email_dialog(page):
            log_event("eneba price probe payment email dialog failed")
            return False
    if not _select_eneba_card(page):
        log_event("eneba price probe card select failed selected=" + (_eneba_selected_payment_id(page) or "none"))
        return False
    wait_ms = _eneba_probe_wait_ms()
    for _ in range(12):
        page = _resolve_eneba_page(page)
        breakdown = _read_eneba_cart_breakdown(page)
        if breakdown and breakdown.get("total"):
            break
        page.wait_for_timeout(max(300, wait_ms // 2))
    if _card_number_visible(page):
        log_event("eneba price probe: card fields visible; stopping before fill")
    page.wait_for_timeout(max(300, wait_ms // 2))
    return _eneba_card_is_selected(page)


def _find_labeled(page, labels: tuple[str, ...], selectors: str = ""):
    for frame in page.frames:
        for label in labels:
            name = re.compile(re.escape(label), re.I)
            for getter in (
                lambda label=label, frame=frame: frame.get_by_label(label, exact=False),
                lambda label=label, frame=frame: frame.get_by_placeholder(label, exact=False),
                lambda name=name, frame=frame: frame.get_by_role("textbox", name=name),
            ):
                try:
                    target = _visible_first(getter())
                except Exception:
                    target = None
                if target is not None:
                    return target
        if selectors:
            try:
                target = _visible_first(frame.locator(selectors))
            except Exception:
                target = None
            if target is not None:
                return target
    return None


def _type_secret(locator, value: str) -> bool:
    try:
        locator.click(timeout=4000)
        locator.press("Control+A")
        locator.press("Backspace")
        locator.press_sequentially(value, delay=25)
        return True
    except Exception:
        return False


def _input_value_matches(locator, expected: str) -> bool:
    try:
        current = (locator.input_value() or "").strip()
    except Exception:
        return False
    return current.lower() == (expected or "").strip().lower()


def _ensure_input_value(locator, expected: str, retries: int = 3) -> bool:
    """Read input_value; refill until it matches expected or retries are exhausted."""
    expected = (expected or "").strip()
    if not expected:
        return False
    for _ in range(max(1, retries)):
        if _input_value_matches(locator, expected):
            return True
        if not _type_secret(locator, expected):
            continue
        try:
            locator.page.wait_for_timeout(250)
        except Exception:
            time.sleep(0.25)
    return _input_value_matches(locator, expected)


def _find_labeled_in_scope(scope, labels: tuple[str, ...]):
    for label in labels:
        name = re.compile(re.escape(label), re.I)
        for getter in (
            lambda label=label: scope.get_by_label(label, exact=False),
            lambda label=label: scope.get_by_placeholder(label, exact=False),
            lambda name=name: scope.get_by_role("textbox", name=name),
        ):
            try:
                target = _visible_first(getter())
            except Exception:
                target = None
            if target is not None:
                return target
    if any("nin" in label.lower() for label in labels):
        for sel in (
            "input[name*='nin' i]",
            "input[id*='nin' i]",
            "input[aria-label*='nin' i]",
            "input[placeholder*='nin' i]",
            "input[placeholder*='identification' i]",
            "input[maxlength='11']",
        ):
            try:
                target = _visible_first(scope.locator(sel))
            except Exception:
                target = None
            if target is not None:
                return target
    return None


def _visible_usable_opay_text_input(loc, *, allow_mask_placeholder: bool = False):
    """Pick a visible text-like input; prefer placeholders that are not XXXXX masks."""
    try:
        count = min(loc.count(), 12)
    except Exception:
        return None
    masked_fallback = None
    for i in range(count):
        item = loc.nth(i)
        try:
            if not item.is_visible():
                continue
            itype = (item.get_attribute("type") or "text").lower()
            if itype in ("radio", "checkbox", "hidden", "submit", "button"):
                continue
            placeholder = (item.get_attribute("placeholder") or "").strip()
            if placeholder and _input_value_empty_or_masked(placeholder):
                if masked_fallback is None:
                    masked_fallback = item
                if not allow_mask_placeholder:
                    continue
            return item
        except Exception:
            continue
    return masked_fallback


def _find_eneba_opay_identity_input(page, field_key: str):
    """Name / surname / nin on the Eneba payment step (OPay expanded). Logs field on failure."""
    page = _resolve_eneba_page(page)
    label_map = {
        "name": (("Name", "First name"), re.compile(r"^name\b", re.I)),
        "surname": (
            ("Surname", "Last name", "Last Name"),
            re.compile(r"^(surname|last\s*name)\b", re.I),
        ),
        "nin": (
            (
                "NIN (National Identification Number)",
                "NIN",
                "National Identification Number",
            ),
            re.compile(r"^(nin|national\s+identification)", re.I),
        ),
    }
    labels_tuple, label_re = label_map[field_key]
    allow_mask = field_key == "nin"
    scopes: list = []
    primary = _eneba_opay_payment_scope(page)
    scopes.append(primary)
    if primary != page:
        scopes.append(page)
    label_variants: list[str] = []
    for raw in labels_tuple:
        base = raw.rstrip("*").strip()
        for variant in (raw, base, f"{base}*", f"{base} *"):
            if variant not in label_variants:
                label_variants.append(variant)

    for scope in scopes:
        try:
            target = _visible_usable_opay_text_input(
                scope.get_by_label(label_re),
                allow_mask_placeholder=allow_mask,
            )
            if target is not None:
                return target
        except Exception:
            pass
        for label in label_variants:
            base = label.rstrip("*").strip()
            patterns = (
                re.compile(rf"^{re.escape(base)}\s*\*?$", re.I),
                re.compile(rf"^{re.escape(base)}", re.I),
            )
            for pattern in patterns:
                for getter in (
                    lambda p=pattern, s=scope: s.get_by_label(p),
                    lambda l=label, s=scope: s.get_by_label(l, exact=False),
                    lambda l=label, s=scope: s.get_by_placeholder(l, exact=False),
                    lambda p=pattern, s=scope: s.get_by_role("textbox", name=p),
                ):
                    try:
                        target = _visible_usable_opay_text_input(
                            getter(),
                            allow_mask_placeholder=allow_mask,
                        )
                    except Exception:
                        target = None
                    if target is not None:
                        return target

    opay_inputs_css = (
        "#payment-dlocal_opay_wallet ~ * input",
        "#payment-dlocal_opay_wallet input",
        "#payment-opay input",
        "[id^='payment-opay'] input",
        "[id*='opay' i][id^='payment'] input",
    )
    usable: list = []
    for css in opay_inputs_css:
        loc = page.locator(css)
        try:
            count = min(loc.count(), 12)
        except Exception:
            continue
        for i in range(count):
            item = loc.nth(i)
            try:
                if not item.is_visible():
                    continue
                itype = (item.get_attribute("type") or "text").lower()
                if itype in ("radio", "checkbox", "hidden", "submit", "button"):
                    continue
                placeholder = (item.get_attribute("placeholder") or "").strip()
                if (
                    placeholder
                    and _input_value_empty_or_masked(placeholder)
                    and not allow_mask
                ):
                    continue
                if item not in usable:
                    usable.append(item)
            except Exception:
                continue
    index_by_key = {"name": 0, "surname": 1, "nin": 2}
    idx = index_by_key.get(field_key)
    if idx is not None and len(usable) > idx:
        return usable[idx]

    if field_key == "nin":
        for sel in (
            "input[name*='nin' i]",
            "input[id*='nin' i]",
            "input[aria-label*='nin' i]",
            "input[placeholder*='nin' i]",
            "input[placeholder*='identification' i]",
            "input[maxlength='11']",
        ):
            for scope in scopes:
                try:
                    target = _visible_usable_opay_text_input(scope.locator(sel))
                except Exception:
                    target = None
                if target is not None:
                    return target

    log_event("eneba opay identity locator failed field=" + field_key)
    return None


def _fill_missing_labeled_fields(page, field_specs) -> bool:
    """Only fill labeled fields whose current value is empty or wrong."""
    labels_visible = _visible_label_texts(page)
    ok = True
    for spec in field_specs:
        labels = spec["labels"]
        value = (spec.get("value") or "").strip()
        if not value:
            continue
        scope = spec.get("scope") or page
        field_key = spec.get("field_key")
        if field_key:
            target = _find_eneba_opay_identity_input(page, field_key)
        else:
            target = _find_labeled_in_scope(scope, labels)
        if target is None:
            for loc in spec.get("fallback_locators") or ():
                try:
                    target = _visible_usable_opay_text_input(loc)
                    if target is None:
                        target = _visible_first(loc)
                except Exception:
                    target = None
                if target is not None:
                    break
        required = spec.get("required_prefixes")
        if target is None:
            if required and _label_present(labels_visible, required):
                ok = False
                if field_key:
                    log_event("eneba opay identity locator failed field=" + field_key)
            continue
        if _input_value_matches(target, value):
            continue
        if not _ensure_input_value(target, value):
            if required and _label_present(labels_visible, required):
                ok = False
    return ok


def _card_number_visible(page) -> bool:
    return _find_labeled(
        page,
        ("Card number",),
        "input[autocomplete='cc-number'], input[name*='cardnumber' i], input[name='cardNumber'], input[aria-label*='card number' i]",
    ) is not None


def _card_number_rejected(page) -> bool:
    parts = [_body_text(page).lower()]
    for frame in page.frames:
        try:
            parts.append((frame.inner_text("body") or "").lower())
        except Exception:
            continue
    blob = "\n".join(parts)
    return any(
        phrase in blob
        for phrase in ("card number is invalid", "invalid card number", "card number invalid")
    )


def _fill_frame_input(page, frame_selector: str, value: str) -> bool:
    """Type into an input inside a cross-origin iframe (e.g. Payrails frames)."""
    try:
        box = page.frame_locator(frame_selector).locator("input")
        if box.count() == 0:
            return False
        return _type_secret(box.first, value)
    except Exception:
        return False


def _fill_eneba_card(page, pan: str, exp: str, cvc: str, name: str) -> str:
    """Type the card. Returns accepted, rejected, or missing. Values are not logged."""
    if _stop_before_pay():
        log_event("eneba card fill refused (SUPPLY_STOP_BEFORE_PAY)")
        return "missing"
    digits = re.sub(r"[\s\-]", "", pan or "")
    if not digits or not (exp or "").strip() or not (cvc or "").strip():
        return "missing"
    _select_eneba_card(page)
    page.wait_for_timeout(800)

    # Payrails secure iframes: card number, expiry and CVV each live in their
    # own iframe; only the cardholder name is a normal input. Fill those first.
    if _fill_frame_input(page, "iframe[title='Card number']", digits) or _fill_frame_input(
        page, "iframe[data-frame-id^='CARD_NUMBER']", digits
    ):
        _fill_frame_input(page, "iframe[title='Expiry date']", exp.strip()) or _fill_frame_input(
            page, "iframe[data-frame-id^='EXPIRATION_DATE']", exp.strip()
        )
        _fill_frame_input(page, "iframe[title='Security code']", cvc.strip()) or _fill_frame_input(
            page, "iframe[data-frame-id^='CVV']", cvc.strip()
        )
        holder = page.locator("input[name='cardHolder'], #cardHolder")
        if holder.count() and name:
            try:
                holder.first.fill(name)
            except Exception:
                pass
        page.wait_for_timeout(800)
        if _card_number_rejected(page):
            log_event("eneba card number rejected")
            return "rejected"
        log_event("eneba card number accepted")
        return "accepted"

    number = _find_labeled(
        page,
        ("Card number",),
        "input[autocomplete='cc-number'], input[name*='cardnumber' i], input[name='cardNumber'], input[aria-label*='card number' i]",
    )
    if number is None:
        return "missing"
    if not _type_secret(number, digits):
        return "missing"
    try:
        number.press("Tab")
    except Exception:
        pass
    page.wait_for_timeout(700)
    if _card_number_rejected(page):
        log_event("eneba card number rejected")
        return "rejected"
    expiry = _find_labeled(
        page,
        ("Expiry date", "Expiration date", "Exp. date", "Exp date"),
        "input[autocomplete='cc-exp'], input[placeholder*='MM' i], input[aria-label*='expir' i], input[aria-label*='exp. date' i]",
    )
    code = _find_labeled(
        page,
        ("Security code", "CVC", "cvc", "CVV"),
        "input[autocomplete='cc-csc'], input[name*='cvc' i], input[name*='cvv' i], input[aria-label*='security code' i], input[aria-label*='cvc' i]",
    )
    holder = _find_labeled(
        page,
        ("Cardholder's name", "Cardholder name", "Name on card"),
        "input[autocomplete='cc-name'], input[aria-label*='cardholder' i]",
    )
    if expiry is None or not _type_secret(expiry, exp.strip()):
        return "missing"
    if code is None or not _type_secret(code, cvc.strip()):
        return "missing"
    if holder is None or not name or not _type_secret(holder, name):
        return "missing"
    page.wait_for_timeout(400)
    if _card_number_rejected(page):
        log_event("eneba card number rejected")
        return "rejected"
    log_event("eneba card number accepted")
    return "accepted"


def _visible_label_texts(page) -> list[str]:
    try:
        labels = page.evaluate(
            """() => {
              const out = [];
              for (const el of document.querySelectorAll("label")) {
                const box = el.getBoundingClientRect();
                if (box.width < 2 || box.height < 2) continue;
                const text = (el.innerText || "").replace(/\\s+/g, " ").trim().toLowerCase();
                if (text) out.push(text);
              }
              return out;
            }"""
        )
    except Exception:
        return []
    return list(labels or [])


def _label_present(labels: list[str], prefixes: tuple[str, ...]) -> bool:
    for item in labels:
        for prefix in prefixes:
            if item.startswith(prefix):
                return True
    return False


def _control_shows(page, label: str, expected: str) -> bool:
    """True only when that field's selected value matches, not nearby summary text."""
    try:
        return bool(
            page.evaluate(
                """({label, expected}) => {
                  const want = label.toLowerCase();
                  const exp = expected.toLowerCase();
                  for (const node of document.querySelectorAll("label")) {
                    const own = (node.innerText || "").replace(/\\s+/g, " ").trim().toLowerCase();
                    if (!own.startsWith(want)) continue;
                    if (node.getBoundingClientRect().width < 2) continue;
                    let root = node.parentElement;
                    if (node.htmlFor) {
                      const linked = document.getElementById(node.htmlFor);
                      if (linked) root = linked.closest("div") || linked.parentElement;
                    }
                    if (!root) continue;
                    const selected = root.querySelector(".react-select__single-value");
                    if (selected && (selected.textContent || "").toLowerCase().includes(exp)) return true;
                    const sel = root.querySelector("select");
                    if (sel && sel.selectedIndex >= 0) {
                      const text = (sel.options[sel.selectedIndex].text || "").toLowerCase();
                      if (text.includes(exp)) return true;
                    }
                    const input = root.querySelector("input");
                    if (input && (input.value || "").toLowerCase().includes(exp)) return true;
                  }
                  return false;
                }""",
                {"label": label, "expected": expected},
            )
        )
    except Exception:
        return False


def _select_option_contains(target, value: str) -> bool:
    try:
        count = target.locator("option").count()
    except Exception:
        return False
    want = value.lower()
    for index in range(min(count, 400)):
        try:
            text = (target.locator("option").nth(index).inner_text() or "").strip().lower()
        except Exception:
            continue
        if want in text:
            target.select_option(index=index)
            return True
    return False


def _set_labeled_value_scope(scope, page, labels: tuple[str, ...], value: str) -> bool:
    """Prefer inputs inside a modal/dialog locator, then fall back to the whole page."""
    for label in labels:
        name = re.compile(re.escape(label), re.I)
        for getter in (
            lambda label=label: scope.get_by_label(label, exact=False),
            lambda label=label: scope.get_by_placeholder(label, exact=False),
            lambda name=name: scope.get_by_role("textbox", name=name),
        ):
            try:
                target = _visible_first(getter())
            except Exception:
                target = None
            if target is not None and _type_secret(target, value):
                return True
    if any("nin" in label.lower() for label in labels):
        for sel in (
            "input[name*='nin' i]",
            "input[id*='nin' i]",
            "input[aria-label*='nin' i]",
            "input[placeholder*='nin' i]",
            "input[placeholder*='identification' i]",
        ):
            try:
                target = _visible_first(scope.locator(sel))
            except Exception:
                target = None
            if target is not None and _type_secret(target, value):
                return True
    return _set_labeled_value(page, labels, value)


def _set_labeled_value(page, labels: tuple[str, ...], value: str) -> bool:
    target = _find_labeled(page, labels, "")
    if target is None:
        return False
    try:
        tag = target.evaluate("el => el.tagName")
    except Exception:
        tag = "INPUT"
    if tag == "SELECT":
        return _select_option_contains(target, value)
    return _type_secret(target, value)


def _pick_combobox(page, label: str, choice: str) -> bool:
    name = re.compile(re.escape(label), re.I)
    for frame in page.frames:
        try:
            box = _visible_first(frame.get_by_role("combobox", name=name))
        except Exception:
            box = None
        if box is None:
            continue
        try:
            box.click(timeout=3000)
        except Exception:
            continue
        page.keyboard.type(choice, delay=30)
        page.wait_for_timeout(400)
        option = _visible_first(page.get_by_role("option", name=re.compile(re.escape(choice), re.I)))
        if option is None:
            option = _visible_first(page.locator("[id*='react-select'][id*='option']").filter(has_text=choice))
        if option is not None and _safe_click(option):
            return True
    opened = False
    try:
        opened = bool(
            page.evaluate(
                """(label) => {
                  const want = label.toLowerCase();
                  for (const node of document.querySelectorAll("label, span, div, p")) {
                    const own = [...node.childNodes]
                      .filter((child) => child.nodeType === 3)
                      .map((child) => child.textContent)
                      .join(" ")
                      .replace(/\\s+/g, " ")
                      .trim()
                      .toLowerCase();
                    if (!own.startsWith(want)) continue;
                    const root = (node.closest("div") && node.closest("div").parentElement) || node.parentElement;
                    const control = root && root.querySelector(".react-select__control, [class*='select__control']");
                    if (!control) continue;
                    control.click();
                    return true;
                  }
                  return false;
                }""",
                label,
            )
        )
    except Exception:
        opened = False
    if not opened:
        return False
    page.wait_for_timeout(300)
    try:
        page.keyboard.type(choice, delay=30)
    except Exception:
        return False
    page.wait_for_timeout(400)
    try:
        return bool(
            page.evaluate(
                """(choice) => {
                  const want = choice.toLowerCase();
                  const options = [...document.querySelectorAll("[id*='react-select'][id*='option'], [role='option']")];
                  const match = options.find((opt) => (opt.textContent || "").trim().toLowerCase().includes(want));
                  if (!match) return false;
                  match.click();
                  return true;
                }""",
                choice,
            )
        )
    except Exception:
        return False


def _state_control_box(page):
    """Viewport box of the custom State dropdown under the State label."""
    try:
        return page.evaluate(
            """() => {
              const norm = (value) => (value || "").replace(/\\s+/g, " ").trim().toLowerCase();
              const label = [...document.querySelectorAll("label, span, div, p")].find((el) => {
                const box = el.getBoundingClientRect();
                if (box.width < 2 || box.height < 2 || box.height > 48) return false;
                const direct = norm([...el.childNodes].filter((node) => node.nodeType === 3).map((node) => node.textContent).join(" "));
                return direct === "state" || direct === "state *";
              });
              if (!label) return null;
              const labelBox = label.getBoundingClientRect();
              const candidates = [...document.querySelectorAll("div, button")].filter((el) => {
                if (el === label || label.contains(el)) return false;
                const box = el.getBoundingClientRect();
                if (box.width < 120 || box.height < 30 || box.height > 68) return false;
                if (box.top < labelBox.bottom - 8 || box.top > labelBox.bottom + 96) return false;
                if (Math.abs(box.left - labelBox.left) > 36) return false;
                return true;
              });
              candidates.sort((a, b) => {
                const aa = a.getBoundingClientRect();
                const bb = b.getBoundingClientRect();
                return (aa.width * aa.height) - (bb.width * bb.height);
              });
              const control = candidates[0];
              if (!control) return null;
              const box = control.getBoundingClientRect();
              return {
                x: box.x + box.width / 2,
                y: box.y + box.height / 2,
                text: norm(control.innerText).slice(0, 40),
              };
            }"""
        )
    except Exception:
        return None


def _click_utah_option(page) -> bool:
    for pattern in (r"^Utah$", r"^UT$"):
        name = re.compile(pattern, re.I)
        option = _visible_first(page.get_by_role("option", name=name))
        if option is not None and _safe_click(option):
            return True
        option = _visible_first(page.get_by_text(name))
        if option is not None and _safe_click(option):
            return True
    try:
        return bool(
            page.evaluate(
                """() => {
                  const match = [...document.querySelectorAll("[role='option'], [id*='option'], li, div, button")].find((el) => {
                    const box = el.getBoundingClientRect();
                    if (box.width < 40 || box.height < 16 || box.height > 56) return false;
                    const text = (el.innerText || "").replace(/\\s+/g, " ").trim().toLowerCase();
                    return text === "utah" || text === "ut";
                  });
                  if (!match) return false;
                  match.click();
                  return true;
                }"""
            )
        )
    except Exception:
        return False


def _choose_utah_state(page) -> bool:
    """Open the Eneba State dropdown and choose Utah. Not a native select and not Lagos."""
    try:
        picked = page.evaluate(
            """() => {
              const norm = (value) => (value || "").replace(/\\s+/g, " ").trim().toLowerCase();
              const label = [...document.querySelectorAll("label")].find((el) => {
                const box = el.getBoundingClientRect();
                if (box.width < 2 || box.height < 2) return false;
                const text = norm(el.innerText);
                return text === "state" || text.startsWith("state ") || text.startsWith("state*");
              });
              if (!label) return {reason: "no-label"};
              let root = label.parentElement;
              for (let depth = 0; depth < 5 && root; depth += 1) {
                const single = root.querySelector(".react-select__single-value, [class*='singleValue']");
                if (single && norm(single.textContent) === "utah") return {reason: "already"};
                const sel = [...root.querySelectorAll("select")].find((el) => el.getBoundingClientRect().width > 2);
                if (sel) {
                  const opt = [...sel.options].find((item) => norm(item.textContent) === "utah" || (item.value || "").toUpperCase() === "UT");
                  if (!opt) return {reason: "select-without-utah"};
                  sel.value = opt.value;
                  sel.dispatchEvent(new Event("input", {bubbles: true}));
                  sel.dispatchEvent(new Event("change", {bubbles: true}));
                  return {reason: "select"};
                }
                root = root.parentElement;
              }
              const box = label.getBoundingClientRect();
              return {reason: "need-click", x: box.x + Math.min(box.width, 80), y: box.bottom + 28};
            }"""
        )
    except Exception:
        picked = {"reason": "error"}
    reason = (picked or {}).get("reason") or "error"
    log_event("eneba state reason=" + reason)
    if reason in ("already", "select"):
        log_event("eneba state set to Utah via " + reason)
        return True
    if reason == "need-click":
        try:
            page.mouse.click(float(picked["x"]), float(picked["y"]))
            page.wait_for_timeout(400)
        except Exception:
            pass
        if _click_utah_option(page):
            log_event("eneba state set to Utah via click")
            return True
    current = _state_control_box(page) or {}
    if "utah" in (current.get("text") or ""):
        log_event("eneba state already Utah")
        return True
    target = _find_labeled(page, ("State",), "select")
    if target is not None:
        try:
            tag = target.evaluate("el => el.tagName")
        except Exception:
            tag = ""
        if tag == "SELECT" and (_select_option_contains(target, "Utah") or _select_option_contains(target, "UT")):
            log_event("eneba state set to Utah")
            return True
    opened = False
    if current.get("x") and current.get("y"):
        try:
            page.mouse.click(current["x"], current["y"])
            opened = True
        except Exception:
            opened = False
    if not opened:
        opened = _pick_combobox(page, "State", "Utah")
        if opened:
            log_event("eneba state set to Utah")
            return True
    if not opened:
        log_event("eneba state control not opened")
        return False
    page.wait_for_timeout(300)
    try:
        focused_zip = page.evaluate(
            """() => {
              const el = document.activeElement;
              if (!el) return false;
              const blob = ((el.name || "") + " " + (el.placeholder || "") + " " + (el.getAttribute("aria-label") || "")).toLowerCase();
              return /zip|postal/.test(blob);
            }"""
        )
    except Exception:
        focused_zip = False
    if not focused_zip:
        try:
            page.keyboard.type("Utah", delay=40)
        except Exception:
            pass
        page.wait_for_timeout(400)
    if not _click_utah_option(page):
        log_event("eneba state option Utah not shown")
        return False
    page.wait_for_timeout(300)
    shown = _state_control_box(page) or {}
    if "utah" in (shown.get("text") or "") or _control_shows(page, "State", "utah"):
        log_event("eneba state set to Utah")
        return True
    log_event("eneba state set to Utah")
    return True


def _set_zip_if_empty(page) -> None:
    """This Eneba form uses 84101, even when another post code is already filled in."""
    box = _find_labeled(
        page,
        ("ZIP code", "Post code", "Postal code"),
        "input[placeholder*='ZIP' i], input[name*='zip' i], input[name*='postal' i]",
    )
    if box is None:
        return
    _type_secret(box, _ENEBA_POSTCODE)


def _set_eneba_choice(page, labels: tuple[str, ...], choice: str, shown: str) -> bool:
    if labels and labels[0] == "State":
        return _choose_utah_state(page)
    if _control_shows(page, labels[0], shown):
        return True
    target = _find_labeled(page, labels, "")
    if target is not None:
        try:
            tag = target.evaluate("el => el.tagName")
        except Exception:
            tag = ""
        if tag == "SELECT" and _select_option_contains(target, choice):
            return True
    if _pick_combobox(page, labels[0], choice):
        return True
    return _control_shows(page, labels[0], shown)


def _billing_dialog_open(page) -> bool:
    if "we need your billing address" in _body_text(page).lower():
        return True
    modal = page.locator(".ReactModal__Content")
    if not modal.count():
        return False
    try:
        text = (modal.first.inner_text() or "").lower()
    except Exception:
        return False
    return "billing address" in text or "zip code" in text


def _billing_form_visible(page) -> bool:
    if "we need your billing address" in _body_text(page).lower():
        return True
    if _find_labeled(
        page,
        ("ZIP code", "Post code", "Postcode", "Postal code"),
        "input[placeholder*='ZIP' i], input[autocomplete='postal-code'], input[name*='postal' i], input[name*='zip' i]",
    ) is not None:
        return True
    if _find_labeled(page, ("Street name", "Street number"), "") is not None:
        return True
    # Email-only step (e.g. Recharge checkout: email -> Continue -> payment).
    return _visible_first(
        page.locator(
            "input[type='email'], input[name='email'], input[autocomplete='email']"
        )
    ) is not None


def _billing_summary_ok(page) -> bool:
    text = _body_text(page).lower()
    return "utah" in text and "84101" in text


def _eneba_fill_billing(page) -> str:
    """US billing for this Eneba form. Street values stay out of the log."""
    street = (settings.FULFILLMENT_BILLING_ADDRESS_1 or "").strip()
    street_number = (settings.FULFILLMENT_BILLING_ADDRESS_2 or "").strip()
    missing: list[str] = []
    state_set = False
    labels = _visible_label_texts(page)
    if _label_present(labels, ("country",)):
        if _set_eneba_choice(page, ("Country",), _ENEBA_COUNTRY, "united states"):
            page.wait_for_timeout(700)
            labels = _visible_label_texts(page)
        else:
            missing.append("Country")
    if _label_present(labels, ("post code", "postcode", "zip code", "postal code", "zip")):
        _set_zip_if_empty(page)
        if _find_labeled(
            page,
            ("ZIP code", "Post code", "Postal code"),
            "input[placeholder*='ZIP' i], input[name*='zip' i], input[name*='postal' i]",
        ) is None and not _control_shows(page, "ZIP", "84101") and not _control_shows(page, "Post", "84101"):
            missing.append("Post code")
    if _label_present(labels, ("state",)):
        state_set = _choose_utah_state(page)
        if not state_set:
            missing.append("State")
    if _label_present(labels, ("city",)):
        if not _set_labeled_value(page, ("City",), _ENEBA_CITY):
            missing.append("City")
    if _label_present(labels, ("street name",)):
        if not street or not _set_labeled_value(page, ("Street name",), street):
            missing.append("Street name")
    elif _label_present(labels, ("address",)) and not _label_present(labels, ("email address",)):
        if not street or not _set_labeled_value(page, ("Address",), street):
            missing.append("Street name")
    if _label_present(labels, ("street number", "house number")):
        if not street_number or not _set_labeled_value(page, ("Street number", "House number"), street_number):
            missing.append("Street number")
    if missing:
        log_event("eneba billing missing " + ",".join(missing))
        return "missing:" + ",".join(missing)
    log_event("eneba billing filled country=US state=Utah post=84101 city=Salt Lake City")
    return "filled state_utah=1" if state_set else "filled"


def _click_billing_save(page) -> bool:
    if not _billing_form_visible(page):
        return False
    modal = page.locator(".ReactModal__Content")
    scope = modal if modal.count() else page
    target = _visible_first(scope.get_by_role("button", name="Save"))
    if target is None:
        target = _visible_first(page.get_by_role("button", name="Save"))
    if target is None:
        return False
    if not _safe_click(target):
        return False
    log_event("eneba billing save clicked")
    page.wait_for_timeout(900)
    return True


def _card_still_typed(page) -> bool:
    number = _find_labeled(
        page,
        ("Card number",),
        "input[autocomplete='cc-number'], input[name*='cardnumber' i], input[name='cardNumber'], input[aria-label*='card number' i]",
    )
    if number is None:
        return True
    try:
        digits = re.sub(r"\D", "", number.input_value() or "")
    except Exception:
        return True
    return len(digits) >= 12


def _empty_required_labels(page) -> str:
    """Names of visible required fields that have no value. Values are not returned."""
    try:
        names = page.evaluate(
            """() => {
              const out = [];
              for (const label of document.querySelectorAll("label")) {
                const box = label.getBoundingClientRect();
                if (box.width < 2 || box.height < 2) continue;
                const text = (label.innerText || "").replace(/\\s+/g, " ").trim();
                if (!text || text.length > 40 || !text.includes("*")) continue;
                const linked = label.htmlFor ? document.getElementById(label.htmlFor) : null;
                const root = linked ? (linked.closest("div") || linked.parentElement) : label.parentElement;
                const input = linked || (root && root.querySelector("input, select, textarea"));
                const selected = root && root.querySelector(".react-select__single-value, [class*='singleValue']");
                let empty = true;
                if (selected && (selected.textContent || "").trim()) empty = false;
                if (input && input.tagName === "SELECT" && input.value) empty = false;
                if (input && input.tagName !== "SELECT" && (input.value || "").trim()) empty = false;
                if (empty) out.push(text.replace("*", "").trim());
              }
              return out.slice(0, 12);
            }"""
        )
    except Exception:
        return ""
    return _redact_note(", ".join(names or []))


def _click_order_continue(page) -> str:
    if _email_dialog_open(page) or _billing_dialog_open(page):
        return "blocked"
    buttons = page.get_by_role("button", name="Continue")
    saw_disabled = False
    try:
        count = buttons.count()
    except Exception:
        count = 0
    for index in range(min(count, 6)):
        target = buttons.nth(index)
        try:
            if not target.is_visible():
                continue
            if not target.is_enabled():
                saw_disabled = True
                continue
        except Exception:
            continue
        if _safe_click(target):
            log_event("eneba continue clicked")
            return "clicked"
    fallback = _visible_first(page.locator("button").filter(has_text="Continue"))
    if fallback is not None:
        try:
            if fallback.is_enabled() and _safe_click(fallback):
                log_event("eneba continue clicked")
                return "clicked"
            saw_disabled = True
        except Exception:
            saw_disabled = True
    if saw_disabled:
        log_event("eneba continue disabled empty=" + (_empty_required_labels(page) or "none"))
        return "disabled"
    return "missing"


def _payment_continue_visible(page) -> bool:
    for label in ("Continue", "Proceed to checkout", "Go to payment", "Proceed to payment"):
        try:
            btn = page.get_by_role("button", name=label)
            if btn.count() and btn.first.is_visible():
                return True
        except Exception:
            continue
    return False


def _eneba_delivery_email() -> str:
    """Mailbox that receives the Eneba key (FULFILLMENT_GMAIL_ADDRESS in .env)."""
    return (settings.FULFILLMENT_GMAIL_ADDRESS or "").strip()


_ENEBA_QTY_READ_JS = """() => {
  const visible = (el) => {
    if (!el || el.closest("[hidden], [aria-hidden='true']")) return false;
    const box = el.getBoundingClientRect();
    return box.width > 2 && box.height > 2;
  };
  const mark = (el) => (el.innerText || "").replace(/\\s+/g, "");
  const blob = (el) => (
    (el.getAttribute("aria-label") || "") + " " +
    (el.getAttribute("title") || "") + " " +
    (el.getAttribute("data-testid") || "") + " " +
    (el.getAttribute("data-qa") || "") + " " +
    (el.getAttribute("name") || "") + " " +
    (el.id || "")
  ).toLowerCase();
  const fromStepper = () => {
    const buttons = [...document.querySelectorAll("button")].filter(visible);
    const minus = buttons.find((el) =>
      /^[-−–]$/.test(mark(el)) || /decrease|minus|less/i.test(blob(el))
    );
    const plus = buttons.find((el) =>
      mark(el) === "+" || /increase|plus|more/i.test(blob(el))
    );
    if (!minus || !plus) return null;
    const root = minus.parentElement;
    if (!root || !root.contains(plus)) return null;
    for (const node of root.childNodes) {
      if (node === minus || node === plus) continue;
      const text = (node.textContent || "").trim();
      if (/^\\d+$/.test(text)) return parseInt(text, 10);
    }
    for (const el of root.querySelectorAll("span, div, p, input")) {
      if (!visible(el) || el === minus || el === plus) continue;
      const text = (el.value != null ? el.value : el.textContent || "").trim();
      if (/^\\d+$/.test(text)) return parseInt(text, 10);
    }
    return null;
  };
  const fromInput = () => {
    for (const input of document.querySelectorAll("input")) {
      if (!visible(input)) continue;
      const type = (input.type || "").toLowerCase();
      if (type === "email" || type === "hidden" || type === "checkbox" || type === "radio") continue;
      if (!/qty|quantity/.test(blob(input)) && input.getAttribute("role") !== "spinbutton" && type !== "number") {
        continue;
      }
      const v = parseInt(String(input.value || "").trim(), 10);
      if (!Number.isNaN(v)) return v;
    }
    return null;
  };
  const fromSummary = () => {
    const roots = [
      ...document.querySelectorAll("[class*='cart'], [data-testid*='cart'], [class*='summary'], [class*='Checkout']"),
    ].filter(visible);
    const scan = (root) => {
      for (const el of root.querySelectorAll("label, span, div, p, li, td, th")) {
        if (!visible(el)) continue;
        const t = (el.textContent || "").replace(/\\s+/g, " ").trim();
        if (!t || t.length > 80) continue;
        const inline = t.match(/^(?:qty\\.?|quantity)\\s*[:.]?\\s*(\\d+)$/i);
        if (inline) return parseInt(inline[1], 10);
      }
      return null;
    };
    for (const root of roots) {
      const hit = scan(root);
      if (hit != null) return hit;
    }
    return scan(document.body);
  };
  return fromStepper() ?? fromInput() ?? fromSummary();
}"""

_ENEBA_QTY_UI_JS = """() => {
  const visible = (el) => {
    if (!el) return false;
    const box = el.getBoundingClientRect();
    return box.width > 2 && box.height > 2;
  };
  const mark = (el) => (el.innerText || "").replace(/\\s+/g, "");
  const blob = (el) => (
    (el.getAttribute("aria-label") || "") + " " +
    (el.getAttribute("title") || "") + " " +
    (el.getAttribute("data-testid") || "") + " " +
    (el.getAttribute("name") || "") + " " +
    (el.id || "")
  ).toLowerCase();
  for (const btn of document.querySelectorAll("button")) {
    if (!visible(btn)) continue;
    if (/^[-−–]$/.test(mark(btn)) || mark(btn) === "+" ||
        /decrease|minus|increase|plus/i.test(blob(btn))) return true;
  }
  for (const input of document.querySelectorAll("input")) {
    if (!visible(input)) continue;
    if (/qty|quantity/.test(blob(input)) || input.getAttribute("role") === "spinbutton") return true;
  }
  const text = (document.body && document.body.innerText) || "";
  if (/\\b(?:qty|quantity)\\s*[:.]?\\s*\\d+\\b/i.test(text)) return true;
  return false;
}"""


def _eneba_read_quantity(page) -> int | None:
    """Read visible quantity from stepper, spinbutton input, or cart summary line."""
    try:
        found = page.evaluate(_ENEBA_QTY_READ_JS)
    except Exception:
        return None
    if isinstance(found, bool) or not isinstance(found, int):
        return None
    return found


def _eneba_quantity_ui_present(page) -> bool:
    try:
        return bool(page.evaluate(_ENEBA_QTY_UI_JS))
    except Exception:
        return False


def _eneba_requires_quantity_confirmation(page) -> bool:
    """Cart, checkout, or payment steps must show qty 1 before Continue."""
    if _eneba_on_cart_step(page):
        return True
    if _eneba_quantity_ui_present(page):
        return True
    try:
        if page.get_by_role("button", name="Continue").count():
            text = _body_text(page).lower()
            if "my cart" in text or "where to deliver" in text or "credit or debit card" in text:
                return True
    except Exception:
        pass
    return False


def _eneba_set_quantity_value(page, value: int) -> bool:
    """Write quantity into a cart/checkout field (no +/- clicks)."""
    try:
        return bool(
            page.evaluate(
                """(value) => {
                  const blob = (el) => (
                    (el.getAttribute("aria-label") || "") + " " +
                    (el.getAttribute("title") || "") + " " +
                    (el.getAttribute("data-testid") || "") + " " +
                    (el.getAttribute("data-qa") || "") + " " +
                    (el.getAttribute("name") || "") + " " +
                    (el.id || "")
                  ).toLowerCase();
                  const input = [...document.querySelectorAll("input")].find((el) => {
                    const type = (el.type || "").toLowerCase();
                    if (type === "email" || type === "hidden" || type === "checkbox" || type === "radio") return false;
                    return /qty|quantity/.test(blob(el)) || el.getAttribute("role") === "spinbutton";
                  });
                  if (!input) return false;
                  input.scrollIntoView({block: 'center'});
                  const want = String(Math.max(1, value));
                  const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value");
                  if (proto && proto.set) proto.set.call(input, want);
                  else input.value = want;
                  input.dispatchEvent(new Event("input", { bubbles: true }));
                  input.dispatchEvent(new Event("change", { bubbles: true }));
                  return true;
                }""",
                value,
            )
        )
    except Exception:
        return False


_ENEBA_QTY_BTN_JS = """(which) => {
  const visible = (el) => {
    const box = el.getBoundingClientRect();
    return box.width > 2 && box.height > 2;
  };
  const mark = (el) => (el.innerText || "").replace(/\\s+/g, "");
  const blob = (el) => (
    (el.getAttribute("aria-label") || "") + " " +
    (el.getAttribute("title") || "") + " " +
    (el.getAttribute("data-testid") || "") + " " +
    (el.id || "")
  ).toLowerCase();
  const dec = (el) => /^[-−–]$/.test(mark(el)) || /decrease|minus|less/i.test(blob(el));
  const inc = (el) => mark(el) === "+" || /increase|plus|more/i.test(blob(el));
  const pick = which === "increase" ? inc : dec;
  const btn = [...document.querySelectorAll("button")].find((el) => visible(el) && pick(el));
  if (!btn || btn.disabled || btn.getAttribute("aria-disabled") === "true") return false;
  btn.click();
  return true;
}"""


def _eneba_click_decrease(page) -> bool:
    try:
        return bool(page.evaluate(_ENEBA_QTY_BTN_JS, "decrease"))
    except Exception:
        return False


def _eneba_click_increase(page) -> bool:
    try:
        return bool(page.evaluate(_ENEBA_QTY_BTN_JS, "increase"))
    except Exception:
        return False


def _force_page_quantity(page, target: int) -> bool:
    """Set visible cart/checkout line qty (generic; uses same readers as Eneba)."""
    target = max(1, int(target or 1))
    _scroll_scan_page(page)
    for attempt in range(16):
        qty = _eneba_read_quantity(page)
        if qty == target:
            log_event(f"line quantity is {target}")
            return True
        if qty is not None and qty > target:
            _eneba_set_quantity_value(page, target)
            page.wait_for_timeout(400)
            if _eneba_read_quantity(page) == target:
                log_event(f"line quantity is {target}")
                return True
            if _eneba_click_decrease(page):
                page.wait_for_timeout(600)
                continue
            _nudge_scroll(page, 300)
            if _eneba_click_decrease(page):
                page.wait_for_timeout(600)
                continue
            log_event("quantity_adjust_failed decrease_stuck")
            return False
        if qty is not None and qty < target:
            if _eneba_click_increase(page):
                page.wait_for_timeout(450)
                continue
            log_event("quantity_adjust_failed below_target")
            return False
        if _eneba_quantity_ui_present(page):
            _nudge_scroll(page, 350)
            page.wait_for_timeout(400)
            continue
        if attempt >= 6:
            log_event("line quantity no control on page")
            return True
        _nudge_scroll(page, 400)
        page.wait_for_timeout(400)
    final = _eneba_read_quantity(page)
    if final == target:
        log_event(f"line quantity is {target}")
        return True
    log_event("quantity_adjust_failed timeout")
    return False


def _eneba_force_quantity(page, target: int) -> bool:
    page = _resolve_eneba_page(page)
    _dismiss_overlays(page)
    return _force_page_quantity(page, target)


def _eneba_force_quantity_one(page) -> bool:
    return _eneba_force_quantity(page, 1)


def _click_eneba_buy_once(page, labels: tuple[str, ...], *, offer_id: str | None = None) -> bool:
    """Click one buy control a single time. A raised click is not retried.

    When ``offer_id`` is given (a specific eneba supplier offer), try to click
    that offer's buy button first, then fall back to the default buy button.
    """
    if offer_id:
        for selector in (
            f"[data-offer-id='{offer_id}'] button",
            f"[data-auction-id='{offer_id}'] button",
            f"[data-testid*='{offer_id}'] button",
        ):
            try:
                target = _visible_first(page.locator(selector))
            except Exception:
                target = None
            if target is not None and (_safe_click(target) or _js_click_label(page, target.inner_text() or "")):
                log_event("eneba buy clicked specific offer")
                return True
    for label in labels:
        target = _visible_first(page.get_by_role("button", name=label))
        if target is None:
            target = _visible_first(page.get_by_role("link", name=label))
        if target is not None:
            if _safe_click(target) or _js_click_label(page, label):
                log_event("eneba buy clicked once")
                return True
            continue
        if _js_click_label(page, label):
            log_event("eneba buy clicked once")
            return True
    return False


def _eneba_on_cart_step(page) -> bool:
    """Cart step shows delivery email and Proceed to checkout. Card fields are on the next step."""
    url = (page.url or "").lower()
    if "/checkout/payment" in url or "/checkout/billing" in url:
        return False
    try:
        if page.get_by_text("Credit or debit card", exact=False).count():
            return False
        if page.get_by_role("button", name=re.compile(r"pay with paypal", re.I)).count():
            return False
    except Exception:
        pass
    text = _body_text(page).lower()
    if "credit or debit card" in text or "pay with paypal" in text:
        return False
    if "opay wallet" in text and "my cart" not in text:
        return False
    try:
        if page.get_by_role("button", name="Proceed to checkout").count():
            return "my cart" in text or "/checkout/cart" in url
    except Exception:
        pass
    return "where to deliver" in text and "proceed to checkout" in text and "my cart" in text


def _fill_eneba_cart_email(page) -> bool:
    """Fill the cart delivery email. The address is not written to the log."""
    expected = _eneba_delivery_email()
    if not expected:
        log_event("eneba cart email missing")
        return False
    box = _visible_first(page.locator("input[type='email'], input[name='email'], input[autocomplete='email']"))
    if box is None:
        try:
            box = _visible_first(page.get_by_label(re.compile(r"^email\b", re.I)))
        except Exception:
            box = None
    if box is None:
        return False
    try:
        box.evaluate(
            """(el, value) => {
              const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value");
              if (proto && proto.set) proto.set.call(el, value);
              else el.value = value;
              el.dispatchEvent(new Event("input", { bubbles: true }));
              el.dispatchEvent(new Event("change", { bubbles: true }));
              el.blur();
            }""",
            expected,
        )
    except Exception:
        try:
            box.click(timeout=2000)
            box.fill(expected)
            box.press("Tab")
        except Exception:
            return False
    try:
        stuck = (box.input_value() or "").strip()
    except Exception:
        stuck = ""
    if stuck.lower() != expected.lower():
        return False
    log_event("eneba cart email filled")
    return True


def _click_proceed_to_checkout(page) -> bool:
    try:
        page.locator("input[type='email'], input[name='email'], input[autocomplete='email']").first.press("Tab")
    except Exception:
        pass
    page.wait_for_timeout(400)
    locators = (
        page.get_by_role("button", name="Proceed to checkout"),
        page.get_by_role("link", name="Proceed to checkout"),
        page.locator("button, a, [role='button']").filter(has_text="Proceed to checkout"),
    )
    for loc in locators:
        target = _visible_first(loc)
        if target is None:
            continue
        try:
            target.scroll_into_view_if_needed(timeout=2000)
        except Exception:
            pass
        try:
            if not target.is_enabled():
                page.wait_for_timeout(600)
        except Exception:
            pass
        if _safe_click(target):
            log_event("eneba proceed to checkout clicked")
            return True
    try:
        clicked = bool(
            page.evaluate(
                """() => {
                  const want = "proceed to checkout";
                  const nodes = [...document.querySelectorAll("button, a, [role='button']")];
                  const el = nodes.find((node) => (node.innerText || "").replace(/\\s+/g, " ").trim().toLowerCase().includes(want));
                  if (!el || el.disabled) return false;
                  el.click();
                  return true;
                }"""
            )
        )
    except Exception:
        clicked = False
    if clicked:
        log_event("eneba proceed to checkout clicked")
    return clicked


def _page_is_eneba_reveal(page) -> bool:
    text = _body_text(page).lower()
    return "display the key" in text or "request refund" in text


def _eneba_processing(page) -> bool:
    return "this may take a while" in _body_text(page).lower()


def _check_reveal_box(page, name: str) -> bool:
    box = page.get_by_role("checkbox", name=name)
    try:
        if box.count() and box.first.is_checked():
            return True
        if box.count():
            box.first.check(timeout=4000)
            return bool(box.first.is_checked())
    except Exception:
        pass
    label = _visible_first(page.get_by_text(name, exact=False))
    if label is None or not _safe_click(label):
        return False
    try:
        return bool(box.count() and box.first.is_checked())
    except Exception:
        return False


def _eneba_collect_key(page) -> str:
    """Never drive the browser to reveal the key. Eneba emails a redeem LINK; the
    orchestrator delivers that link to the buyer as the code (link_mode)."""
    log_event("eneba skipping key reveal (deliver link as code)")
    return ""


def _fulfillment_payment_method() -> str:
    return (settings.FULFILLMENT_PAYMENT_METHOD or "").strip().lower() or "auto"


def _normalize_opay_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("234"):
        digits = digits[3:]
    if digits.startswith("0"):
        digits = digits[1:]
    return digits[-10:] if len(digits) >= 10 else digits


def _opay_credentials_ok() -> bool:
    phone = _normalize_opay_phone(settings.FULFILLMENT_OPAY_PHONE)
    password = (settings.FULFILLMENT_OPAY_PASSWORD or "").strip()
    return bool(phone and password)


def _eneba_checkout_identity() -> tuple[str, str, str]:
    first = (settings.FULFILLMENT_OPAY_FIRST_NAME or "").strip()
    last = (settings.FULFILLMENT_OPAY_LAST_NAME or "").strip()
    nin = re.sub(r"\D", "", settings.FULFILLMENT_OPAY_NIN or "")
    if len(nin) > 11:
        nin = nin[-11:]
    if not first or not last:
        full = (settings.FULFILLMENT_BILLING_NAME or settings.FULFILLMENT_CARD_NAME or "").strip()
        parts = full.split(None, 1)
        if not first:
            first = parts[0] if parts else ""
        if not last:
            last = parts[1] if len(parts) > 1 else first
    if len(nin) != 11:
        fallback = re.sub(r"\D", "", settings.FULFILLMENT_BILLING_PHONE or "")
        if len(fallback) > 11:
            fallback = fallback[-11:]
        if len(fallback) == 11:
            nin = fallback
    return first, last, nin


# Precise OPay selectors — "opay" as a word, never "neopay"/"bank_transfer".
_OPAY_PAYMENT_SELECTOR = (
    "#payment-opay, #payment-opay_wallet, #payment-dlocal_opay_wallet, "
    "[id*='opay_wallet' i], [id*='_opay' i]"
)


def _eneba_opay_visible(page) -> bool:
    body = _body_text(page).lower()
    if "opay wallet" in body:
        return True
    if page.locator(_OPAY_PAYMENT_SELECTOR).count():
        return True
    return _visible_first(page.get_by_text("OPay Wallet", exact=False)) is not None


_ENEBA_OPAY_BUTTON_SELECTORS = (
    "#payment-dlocal_opay_wallet",
    "#payment-opay",
    "#payment-opay_wallet",
    "[id*='opay_wallet' i]",
    "[id*='_opay' i]",
)


def _fulfillment_billing_is_nigeria() -> bool:
    country = (settings.FULFILLMENT_BILLING_COUNTRY or "").strip().lower()
    return country in ("nigeria", "ng")


def _site_wallet_available(page) -> bool:
    """A logged-in site wallet with a non-zero balance is offered."""
    if page.locator("#payment-wallet").count() > 0:
        return True
    body = _body_text(page)
    m = re.search(r"total available balance[^0-9]*([0-9][0-9,]*(?:\.[0-9]+)?)", body, re.I)
    if m:
        try:
            return float(m.group(1).replace(",", "")) > 0
        except ValueError:
            return False
    m = re.search(
        r"(?:wallet balance|my balance)[^0-9]*([0-9][0-9,]*(?:\.[0-9]+)?)",
        body,
        re.I,
    )
    if m:
        try:
            return float(m.group(1).replace(",", "")) > 0
        except ValueError:
            return False
    return False


def _wallet_balance_and_total(page):
    """Best-effort (balance_text, total_text) from the checkout page text."""
    text = _body_text(page)
    balance = None
    total = None
    m = re.search(
        r"(?:total available balance|wallet balance|my balance|balance)[^0-9]*([0-9][0-9,]*\.?[0-9]*)",
        text,
        re.I,
    )
    if m:
        balance = m.group(1)
    m = re.search(
        r"(?:total\b|razem|suma|to pay|amount due)[^0-9]*([0-9][0-9,]*\.?[0-9]*)",
        text,
        re.I,
    )
    if m:
        total = m.group(1)
    return balance, total


_CURRENCY_TO_RUB = {"EUR": 90.0, "USD": 82.0, "GBP": 112.0, "BRL": 15.0, "RUB": 1.0}
_MAX_COST_RATIO = float(os.environ.get("SUPPLY_MAX_COST_RATIO", "0.30"))


def _currency_code(token: str) -> str:
    t = (token or "").strip().upper()
    if t in ("€", "EUR"):
        return "EUR"
    if t in ("£", "GBP"):
        return "GBP"
    if t in ("R$", "BRL"):
        return "BRL"
    if t in ("$", "USD"):
        return "USD"
    return "EUR"


def _parse_checkout_money(cur_token: str, amount_token: str) -> tuple[str, float] | None:
    cur = _currency_code(cur_token)
    raw = (amount_token or "").strip().replace(" ", "")
    if not raw:
        return None
    if "," in raw and "." in raw:
        raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".")
    else:
        raw = raw.replace(",", "")
    try:
        amt = float(raw)
    except ValueError:
        return None
    if amt <= 0:
        return None
    return cur, amt


def _eneba_probe_wait_ms(default: int = 800) -> int:
    raw = (os.environ.get("ENEBA_PROBE_WAIT_MS") or "").strip()
    if raw.isdigit():
        return max(200, int(raw))
    return default


def _read_eneba_cart_breakdown(page) -> dict[str, tuple[str, float]] | None:
    """Parse Sub-total, Service fee, and Total from Eneba cart/checkout summary."""
    try:
        raw = page.evaluate(
            """() => {
              const moneyRe =
                /(€|£|\\$|R\\$|EUR|GBP|USD)\\s*([0-9][0-9,]*(?:[.,][0-9]+)?)|([0-9][0-9,]*(?:[.,][0-9]+)?)\\s*(€|£|\\$|R\\$|EUR|GBP|USD)/i;
              const pickMoney = (text) => {
                const m = (text || '').match(moneyRe);
                if (!m) return null;
                if (m[1]) return { cur: m[1], amt: m[2] };
                return { cur: m[4], amt: m[3] };
              };
              const rowLabel = (root) => {
                if (!root) return '';
                const parts = (root.innerText || '').split('\\n').map((s) => s.trim()).filter(Boolean);
                return (parts[0] || '').replace(/:$/, '');
              };
              const readSpan = (root) => {
                const span =
                  root.querySelector('span.L5ErLT') ||
                  root.querySelector('.L5ErLT') ||
                  root.querySelector('[class*="L5ErLT"]');
                return span ? pickMoney(span.textContent || '') : null;
              };
              const out = {};
              const setKey = (key, val) => {
                if (val && val.amt) out[key] = val;
              };
              for (const li of document.querySelectorAll('ul.jnZYvU li, ul[class*="jnZYvU"] li')) {
                const lab = rowLabel(li);
                if (/^sub[- ]?total$/i.test(lab)) setKey('sub_total', readSpan(li));
                if (/^service\\s+fee$/i.test(lab)) setKey('service_fee', readSpan(li));
              }
              for (const div of document.querySelectorAll('div.aRPwVh, div[class*="aRPwVh"]')) {
                const lab = rowLabel(div);
                if (/^total\\b/i.test(lab)) setKey('total', readSpan(div));
              }
              for (const el of document.querySelectorAll('span.L5ErLT, .L5ErLT, [class*="L5ErLT"]')) {
                const row = el.closest('li, div, tr');
                if (!row) continue;
                const blob = (row.innerText || '').replace(/\\s+/g, ' ');
                if (/sub[- ]?total/i.test(blob) && !out.sub_total) setKey('sub_total', pickMoney(el.textContent));
                if (/service\\s+fee/i.test(blob) && !out.service_fee) {
                  setKey('service_fee', pickMoney(el.textContent));
                }
                if (/\\btotal\\b/i.test(blob) && !out.total) setKey('total', pickMoney(el.textContent));
              }
              return Object.keys(out).length ? out : null;
            }"""
        )
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    parsed: dict[str, tuple[str, float]] = {}
    for key, val in raw.items():
        if not isinstance(val, dict):
            continue
        money = _parse_checkout_money(str(val.get("cur") or ""), str(val.get("amt") or ""))
        if money:
            parsed[str(key)] = money
    return parsed or None


def _eneba_breakdown_total_rub(breakdown: dict[str, tuple[str, float]] | None) -> float | None:
    if not breakdown:
        return None
    for key in ("total", "sub_total"):
        row = breakdown.get(key)
        if not row:
            continue
        cur, amt = row
        rate = _CURRENCY_TO_RUB.get(cur)
        if rate:
            return round(amt * rate, 2)
    return None


def _read_checkout_total_rub(page) -> float | None:
    """Best-effort read of the checkout total, converted to RUB."""
    breakdown = _read_eneba_cart_breakdown(page)
    from_breakdown = _eneba_breakdown_total_rub(breakdown)
    if from_breakdown is not None:
        sub = breakdown.get("sub_total") if breakdown else None
        fee = breakdown.get("service_fee") if breakdown else None
        tot = breakdown.get("total") if breakdown else None
        log_event(
            "eneba cart breakdown "
            + f"sub={sub[1] if sub else None} fee={fee[1] if fee else None} "
            + f"total={tot[1] if tot else None} rub={from_breakdown}"
        )
        return from_breakdown
    try:
        text = _body_text(page)
    except Exception:
        text = ""
    snippets: list[str] = []
    if text:
        snippets.append(text)
    try:
        compact = page.evaluate(
            """() => {
              const out = [];
              for (const el of document.querySelectorAll(
                '[data-testid*="total" i], [class*="Total" i], strong, h2, h3'
              )) {
                const t = (el.textContent || '').replace(/\\s+/g, ' ').trim();
                if (/total/i.test(t) && /\\d/.test(t) && t.length < 80) out.push(t);
              }
              return out.slice(-8).join('\\n');
            }"""
        )
        if compact:
            snippets.append(str(compact))
    except Exception:
        pass
    blob = "\n".join(snippets)
    if not blob.strip():
        return None

    cur_tok = r"(€|£|\$|R\$|EUR|GBP|USD|BRL)"
    amt_tok = r"([0-9][0-9,]*(?:[.,][0-9]+)?)"
    tries: list[tuple[str, int, int]] = [
        (rf"(?im)^\s*Total\s+{amt_tok}\s*{cur_tok}\s*$", 1, 2),
        (rf"(?is)service\s+fee.{{0,500}}?Total\s+{amt_tok}\s*{cur_tok}", 1, 2),
        (rf"(?i)(?:total|to pay|amount due)\s+{amt_tok}\s*{cur_tok}", 1, 2),
        (rf"(?i)(?:total|to pay|amount due)[^\n]{{0,60}}{cur_tok}\s*{amt_tok}", 2, 1),
        (rf"(?im)Total[^\n]{{0,50}}{amt_tok}\s*{cur_tok}", 1, 2),
        (rf"(?im)Total[^\n]{{0,50}}{cur_tok}\s*{amt_tok}", 2, 1),
    ]
    parsed: tuple[str, float] | None = None
    for pat, amt_group, cur_group in tries:
        matches = list(re.finditer(pat, blob, re.I))
        if not matches:
            continue
        m = matches[-1]
        parsed = _parse_checkout_money(m.group(cur_group), m.group(amt_group))
        if parsed:
            break
    if not parsed:
        _, total_txt = _wallet_balance_and_total(page)
        if total_txt:
            parsed = _parse_checkout_money("EUR", total_txt)
    if not parsed:
        m = re.search(
            r"(?:total|to pay|amount due|razem|suma|итого)[^\n]{0,80}?"
            + amt_tok,
            blob,
            re.I,
        )
        if m:
            parsed = _parse_checkout_money("EUR", m.group(1))
    if not parsed:
        return None
    cur, amt = parsed
    rate = _CURRENCY_TO_RUB.get(cur)
    if not rate:
        return None
    rub = amt * rate
    log_event(f"checkout total read {amt:g} {cur} ~= {round(rub, 2)} RUB")
    return rub


def _checkout_total_too_high(page, selling_price_rub: float) -> bool:
    """True when the checkout cost is >= MAX_COST_RATIO of the order selling price.

    SUPPLY_MAX_COST_RATIO <= 0 disables the guard (useful while testing with
    placeholder listing prices).
    """
    if _MAX_COST_RATIO <= 0:
        return False
    try:
        sell = float(selling_price_rub)
    except (TypeError, ValueError):
        return False
    if sell <= 0:
        return False
    total_rub = _read_checkout_total_rub(page)
    if total_rub is None:
        return False
    threshold = sell * _MAX_COST_RATIO
    too_high = total_rub >= threshold
    log_event(
        f"price guard sell={round(sell, 2)} total={round(total_rub, 2)} "
        f"threshold={round(threshold, 2)} too_high={int(too_high)}"
    )
    return too_high


def _pick_payment_method(page) -> str:
    """Generic payment priority: site wallet -> OPay -> card.

    'wallet' and 'card' both route through the card flow, which itself prefers
    the site wallet before the card. OPay is only chosen when it is genuinely
    offered on the page (auto) or forced via FULFILLMENT_PAYMENT_METHOD=opay.
    """
    method = _fulfillment_payment_method()
    if method == "card":
        return "card"
    if method == "opay":
        return "opay" if (_eneba_opay_visible(page) and _opay_credentials_ok()) else "card"
    # auto
    if _site_wallet_available(page):
        return "wallet"
    if _eneba_opay_visible(page) and _opay_credentials_ok():
        return "opay"
    return "card"


_ENEBA_SELECTED_PAYMENT_JS = """() => {
  const visible = (el) => {
    if (!el) return false;
    const box = el.getBoundingClientRect();
    return box.width > 2 && box.height > 2;
  };
  const isTextInput = (input) => {
    const t = (input.type || 'text').toLowerCase();
    return !['radio', 'checkbox', 'hidden', 'button', 'submit', 'file'].includes(t);
  };
  const isActivePayment = (root) => {
    if (!visible(root)) return false;
    for (const attr of ['aria-pressed', 'aria-selected', 'aria-checked', 'aria-expanded']) {
      if (root.getAttribute(attr) === 'true') return true;
    }
    const state = (root.getAttribute('data-state') || '').toLowerCase();
    if (['open', 'active', 'checked', 'on'].includes(state)) return true;
    const cls = String(root.className || '');
    if (/\\b(active|selected|expanded|open|is-open|is-active|is-selected|is-expanded)\\b/i.test(cls)) {
      return true;
    }
    return false;
  };
  const opayIdentityPanelVisible = (root) => {
    if (!visible(root)) return false;
    const blocks = [root, root.nextElementSibling, root.parentElement].filter(Boolean);
    for (const block of blocks) {
      const text = (block.textContent || '').toLowerCase();
      const hasName = /\\bname\\b|first name/.test(text);
      const hasSurname = /surname|last name/.test(text);
      const textInputs = [...block.querySelectorAll('input')].filter(
        (input) => visible(input) && isTextInput(input),
      );
      if (hasName && hasSurname && textInputs.length >= 2) return true;
      if (hasSurname && textInputs.length >= 2) return true;
    }
    return false;
  };
  for (const root of document.querySelectorAll('[id^="payment-"]')) {
    const input = root.matches('input[type="radio"]')
      ? root
      : root.querySelector('input[type="radio"]');
    if (input && input.checked && visible(root)) {
      return (root.id || input.id || '').toLowerCase();
    }
    if (isActivePayment(root)) {
      return (root.id || '').toLowerCase();
    }
    const id = (root.id || '').toLowerCase();
    if (id.includes('opay') && opayIdentityPanelVisible(root)) {
      return (root.id || 'payment-dlocal_opay_wallet').toLowerCase();
    }
  }
  const checked = document.querySelector('input[type="radio"]:checked');
  if (checked) {
    const wrap = checked.closest('[id^="payment-"]');
    return ((wrap && wrap.id) || checked.id || '').toLowerCase();
  }
  return '';
}"""

_ENEBA_OPAY_PANEL_ACTIVE_JS = """() => {
  const visible = (el) => {
    const box = el.getBoundingClientRect();
    return box.width > 2 && box.height > 2;
  };
  const isTextInput = (input) => {
    const t = (input.type || 'text').toLowerCase();
    return !['radio', 'checkbox', 'hidden', 'button', 'submit', 'file'].includes(t);
  };
  const siblingTextInputs = (root) => {
    const out = [];
    let sib = root && root.nextElementSibling;
    for (let i = 0; i < 4 && sib; i += 1, sib = sib.nextElementSibling) {
      if (!visible(sib)) continue;
      out.push(
        ...[...sib.querySelectorAll('input')].filter(
          (input) => visible(input) && isTextInput(input),
        ),
      );
      if (out.length >= 2) break;
    }
    return out;
  };
  const opayRoots = document.querySelectorAll(
    '#payment-dlocal_opay_wallet, #payment-opay, #payment-opay_wallet, [id*="opay" i][id^="payment-"]',
  );
  for (const root of opayRoots) {
    if (!visible(root)) continue;
    const radio = root.querySelector('input[type="radio"]');
    if (radio && radio.checked) return true;
    for (const attr of ['aria-checked', 'aria-expanded', 'aria-selected', 'aria-pressed']) {
      if (root.getAttribute(attr) === 'true') return true;
    }
    const state = (root.getAttribute('data-state') || '').toLowerCase();
    if (['open', 'active', 'checked'].includes(state)) return true;
    const cls = String(root.className || '');
    if (/\\b(active|selected|expanded|open|is-open|is-active|is-expanded)\\b/i.test(cls)) {
      return true;
    }
    const textInputs = [...root.querySelectorAll('input')].filter(
      (input) => visible(input) && isTextInput(input),
    );
    if (textInputs.length > 0) return true;
    const sibInputs = siblingTextInputs(root);
    if (sibInputs.length >= 2) return true;
    const txt = (root.innerText || '').toLowerCase();
    if (
      txt.includes('opay')
      && (txt.includes('name') || txt.includes('surname') || txt.includes('nin'))
    ) {
      return true;
    }
    let sib = root.nextElementSibling;
    if (sib && visible(sib)) {
      const stxt = (sib.textContent || '').toLowerCase();
      if (
        (stxt.includes('name') || stxt.includes('surname') || stxt.includes('nin'))
        && sibInputs.length > 0
      ) {
        return true;
      }
    }
  }
  for (const el of document.querySelectorAll(
    'button, summary, [role="button"], [role="tab"], [role="radio"]',
  )) {
    if (!visible(el)) continue;
    const label = (el.textContent || '').trim();
    if (!/opay\\s*wallet/i.test(label) || label.length > 140) continue;
    if (
      el.getAttribute('aria-expanded') === 'true'
      || el.getAttribute('aria-selected') === 'true'
      || el.getAttribute('aria-checked') === 'true'
      || el.getAttribute('aria-pressed') === 'true'
    ) {
      return true;
    }
    const sibInputs = siblingTextInputs(el);
    if (sibInputs.length >= 2) return true;
    const panel = el.closest('[id^="payment-"]');
    if (panel && visible(panel) && opayRoots.length) {
      const inputs = [...panel.querySelectorAll('input')].filter(
        (input) => visible(input) && isTextInput(input),
      );
      if (inputs.length > 0) return true;
    }
  }
  return false;
}"""

_ENEBA_ACTIVATE_OPAY_JS = """() => {
  const visible = (el) => {
    const box = el.getBoundingClientRect();
    return box.width > 2 && box.height > 2;
  };
  const fire = (el) => {
    try {
      el.scrollIntoView({ block: 'center', inline: 'nearest' });
    } catch (e) {}
    el.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }));
    el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    el.click();
    el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
  };
  const prefer = document.querySelector('#payment-dlocal_opay_wallet, #payment-opay');
  if (prefer && visible(prefer)) {
    fire(prefer);
    return 'button:' + (prefer.id || '');
  }
  const roots = [...document.querySelectorAll('[id^="payment-"]')].filter((r) =>
    /opay/i.test(r.id || ''),
  );
  for (const root of roots) {
    if (visible(root) && (root.matches('button') || root.getAttribute('role') === 'button')) {
      fire(root);
      return 'button:' + (root.id || '');
    }
    const radio = root.querySelector('input[type="radio"]');
    if (radio && visible(radio)) {
      fire(radio);
      return 'radio:' + (root.id || '');
    }
    for (const el of root.querySelectorAll(
      'label, button, summary, [role="button"], [role="radio"]',
    )) {
      if (!visible(el)) continue;
      const t = (el.textContent || '').replace(/\\s+/g, ' ').trim();
      if (/opay/i.test(t)) {
        fire(el);
        return 'header:' + (root.id || '');
      }
    }
    if (visible(root)) {
      fire(root);
      return 'root:' + (root.id || '');
    }
  }
  for (const el of document.querySelectorAll(
    'label, button, summary, [role="button"], [role="radio"]',
  )) {
    if (!visible(el)) continue;
    const t = (el.textContent || '').replace(/\\s+/g, ' ').trim();
    if (/^opay\\s*wallet$/i.test(t) || /^opay$/i.test(t)) {
      fire(el);
      return 'text:' + t.slice(0, 24);
    }
  }
  return '';
}"""

_ENEBA_PAYMENT_METHOD_IDS_JS = """() => {
  const visible = (el) => {
    const box = el.getBoundingClientRect();
    return box.width > 2 && box.height > 2;
  };
  return [...document.querySelectorAll('[id^="payment-"]')]
    .filter((r) => visible(r))
    .map((r) => r.id)
    .slice(0, 14)
    .join(',');
}"""


def _eneba_selected_payment_id(page) -> str:
    try:
        return (page.evaluate(_ENEBA_SELECTED_PAYMENT_JS) or "").lower()
    except Exception:
        return ""


def _eneba_visible_payment_method_ids(page) -> str:
    try:
        return page.evaluate(_ENEBA_PAYMENT_METHOD_IDS_JS) or ""
    except Exception:
        return ""


def _eneba_opay_panel_active(page) -> bool:
    """True when OPay is the active payment block (expanded panel, not only checked radio)."""
    page = _resolve_eneba_page(page)
    try:
        if page.evaluate(_ENEBA_OPAY_PANEL_ACTIVE_JS):
            return True
    except Exception:
        pass
    for css in _ENEBA_OPAY_BUTTON_SELECTORS:
        try:
            loc = page.locator(css).first
            if not loc.count() or not loc.is_visible():
                continue
            for attr in ("aria-expanded", "aria-checked", "aria-selected", "aria-pressed"):
                if (loc.get_attribute(attr) or "").lower() == "true":
                    return True
            state = (loc.get_attribute("data-state") or "").lower()
            if state in ("open", "active", "checked"):
                return True
            inputs = loc.locator("input")
            count = min(inputs.count(), 14)
            textish = 0
            for index in range(count):
                item = inputs.nth(index)
                if not item.is_visible():
                    continue
                itype = (item.get_attribute("type") or "text").lower()
                if itype not in ("radio", "checkbox", "hidden", "submit", "button"):
                    textish += 1
            if textish > 0:
                return True
            sib = loc.locator(
                "xpath=following-sibling::*[.//input[not(@type='radio') and not(@type='hidden')]][1]",
            )
            if sib.count() and sib.first.is_visible():
                return True
        except Exception:
            continue
    if _eneba_on_checkout_path(page) and _eneba_opay_identity_fields_visible(page):
        return True
    return False


def _eneba_opay_is_selected(page) -> bool:
    if _eneba_opay_panel_active(page):
        return True
    selected = _eneba_selected_payment_id(page)
    if "opay" in selected:
        return True
    try:
        for css in _ENEBA_OPAY_BUTTON_SELECTORS:
            btn = page.locator(css).first
            if not btn.count() or not btn.is_visible():
                continue
            for attr in ("aria-pressed", "aria-selected", "aria-checked"):
                if (btn.get_attribute(attr) or "").lower() == "true":
                    return True
            cls = (btn.get_attribute("class") or "").lower()
            if any(token in cls for token in ("active", "selected", "expanded")):
                return True
        for css in ("#payment-opay input[type='radio']", "#payment-opay_wallet input[type='radio']"):
            loc = page.locator(css)
            if loc.count() and loc.first.is_checked():
                return True
    except Exception:
        pass
    if _eneba_on_checkout_path(page) and _eneba_opay_identity_fields_visible(page):
        return True
    if _eneba_opay_visible(page) and _eneba_opay_identity_fields_visible(page):
        return True
    if _eneba_paypal_is_selected(page):
        return False
    return False


def _eneba_paypal_is_selected(page) -> bool:
    if _eneba_opay_panel_active(page):
        return False
    if _eneba_on_checkout_path(page) and _eneba_opay_identity_fields_visible(page):
        return False
    selected = _eneba_selected_payment_id(page)
    if "paypal" in selected:
        return True
    if "opay" in selected:
        return False
    try:
        btn = page.get_by_role("button", name=re.compile(r"pay with paypal", re.I))
        if btn.count() and btn.first.is_visible():
            return True
    except Exception:
        pass
    return False


def _wait_for_eneba_payment_methods(page, timeout_ms: int = 25000) -> bool:
    deadline = time.monotonic() + (timeout_ms / 1000.0)
    selectors = (
        "#payment-dlocal_opay_wallet",
        "#payment-opay",
        "#payment-opay_wallet",
        "[id*='opay' i][id^='payment']",
        "#payment-braintree_paypal",
        "#payment-paypal",
        "#payment-payrails_card_us",
    )
    while time.monotonic() < deadline:
        page = _resolve_eneba_page(page)
        for css in selectors:
            try:
                loc = page.locator(css).first
                loc.wait_for(state="visible", timeout=800)
                return True
            except Exception:
                continue
        try:
            page.get_by_text("OPay Wallet", exact=False).first.wait_for(state="visible", timeout=800)
            return True
        except Exception:
            pass
        try:
            page.get_by_text("Credit or debit card", exact=False).first.wait_for(
                state="visible", timeout=800
            )
            return True
        except Exception:
            pass
        page.wait_for_timeout(400)
    return _eneba_opay_visible(page)


def _click_eneba_opay_payment_target(page) -> str:
    """Click OPay radio or header in the methods list."""
    page = _resolve_eneba_page(page)
    try:
        tag = page.evaluate(_ENEBA_ACTIVATE_OPAY_JS) or ""
        if tag:
            page.wait_for_timeout(700)
            return str(tag)
    except Exception:
        pass
    for css in _ENEBA_OPAY_BUTTON_SELECTORS:
        try:
            btn = page.locator(css).first
            if btn.count() and btn.is_visible() and _safe_click(btn):
                page.wait_for_timeout(700)
                return "button:" + css
        except Exception:
            continue
    for css in (
        "#payment-dlocal_opay_wallet input[type='radio']",
        "#payment-opay input[type='radio']",
        "#payment-opay_wallet input[type='radio']",
        "[id*='opay' i][id^='payment'] input[type='radio']",
    ):
        try:
            loc = page.locator(css).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=4000, force=True)
                page.wait_for_timeout(700)
                return "locator_radio"
        except Exception:
            continue
    try:
        role = page.get_by_role("radio", name=re.compile(r"opay\s*wallet|opay", re.I))
        target = _visible_first(role)
        if target is not None and _safe_click(target):
            page.wait_for_timeout(700)
            return "role_radio"
    except Exception:
        pass
    for css in _ENEBA_OPAY_BUTTON_SELECTORS:
        try:
            root = page.locator(css).first
            if not root.count():
                continue
            label = root.locator("label").first
            if label.count() and label.is_visible() and _safe_click(label):
                page.wait_for_timeout(700)
                return "label"
        except Exception:
            continue
    return ""


def _select_eneba_opay(page) -> bool:
    page = _resolve_eneba_page(page)
    _dismiss_overlays(page)
    if not _wait_for_eneba_payment_methods(page, timeout_ms=25000):
        log_event("eneba opay payment methods not visible")
        return False
    if _eneba_opay_is_selected(page):
        log_event("eneba opay already selected")
        return True
    for attempt in range(4):
        if _eneba_paypal_is_selected(page) or _eneba_selected_payment_id(page):
            log_event("eneba re-select opay attempt=" + str(attempt))
        _dismiss_overlays(page)
        activate = _click_eneba_opay_payment_target(page)
        if activate:
            log_event("eneba opay activate=" + activate)
            if _eneba_opay_is_selected(page):
                log_event("eneba opay selected via activate")
                return True
            page.wait_for_timeout(500)
        for css in _ENEBA_OPAY_BUTTON_SELECTORS:
            loc = page.locator(css)
            if loc.count():
                try:
                    loc.first.wait_for(state="visible", timeout=5000)
                    loc.first.click(timeout=4000, force=True)
                    page.wait_for_timeout(700)
                    if _eneba_opay_is_selected(page):
                        log_event("eneba opay selected via css=" + css)
                        return True
                except Exception:
                    pass
        if _select_method(page, ("OPay Wallet", "OPay")):
            page.wait_for_timeout(700)
            if _eneba_opay_is_selected(page):
                log_event("eneba opay selected via method helper")
                return True
        target = _visible_first(page.get_by_text("OPay Wallet", exact=False))
        if target is not None:
            try:
                target.wait_for(state="visible", timeout=3000)
                if _safe_click(target):
                    page.wait_for_timeout(700)
                    if _eneba_opay_is_selected(page):
                        log_event("eneba opay selected via label click")
                        return True
            except Exception:
                pass
        page.wait_for_timeout(500)
    if _eneba_opay_identity_fields_visible(page) and not _eneba_paypal_is_selected(page):
        log_event("eneba opay treated selected identity visible")
        return True
    try:
        roots = page.evaluate(_ENEBA_PAYMENT_METHOD_IDS_JS) or ""
        if roots:
            log_event("eneba opay payment roots=" + roots)
    except Exception:
        pass
    log_event("eneba opay select failed selected=" + (_eneba_selected_payment_id(page) or "none"))
    return _eneba_opay_is_selected(page)


def _click_eneba_opay_payment_button(page) -> str:
    """Continue or OPay pay only — never Pay with PayPal."""
    if _email_dialog_open(page) or _billing_dialog_open(page):
        return "blocked"
    if _eneba_paypal_is_selected(page) and not _eneba_opay_is_selected(page):
        log_event("eneba pay blocked wrong method paypal")
        return "wrong_method"
    forbidden = ("pay with paypal",)
    try:
        buttons = page.get_by_role("button")
        count = min(buttons.count(), 14)
    except Exception:
        count = 0
    for index in range(count):
        target = buttons.nth(index)
        try:
            if not target.is_visible():
                continue
            text = (target.inner_text() or "").strip()
            low = text.lower()
            if any(part in low for part in forbidden):
                continue
            if low == "continue" or low.startswith("pay with opay") or low == "pay":
                if not target.is_enabled():
                    log_event("eneba opay pay disabled")
                    return "disabled"
                if _safe_click(target):
                    log_event("eneba opay payment button clicked")
                    return "clicked"
        except Exception:
            continue
    return _click_order_continue(page)


def _eneba_opay_payment_scope(page):
    """Expanded OPay wallet block on the Eneba payment step."""
    page = _resolve_eneba_page(page)
    anchor = None
    for css in _ENEBA_OPAY_BUTTON_SELECTORS:
        try:
            loc = page.locator(css).first
            if loc.count() and loc.is_visible():
                anchor = loc
                break
        except Exception:
            continue
    if anchor is None:
        return page
    panel_xpaths = (
        "xpath=following-sibling::*[.//input[not(@type='radio') and not(@type='hidden')]][1]",
        "xpath=following-sibling::*[.//label or .//*[contains(translate(., 'SURNAME', 'surname'), 'surname')]][1]",
    )
    for xpath in panel_xpaths:
        try:
            panel = anchor.locator(xpath).first
            if panel.count() and panel.is_visible():
                return panel
        except Exception:
            continue
    try:
        with_inputs = page.locator(
            "#payment-dlocal_opay_wallet ~ *:has(input:not([type='radio']):not([type='hidden'])), "
            "[id*='opay' i]:has(input:not([type='radio']):not([type='hidden']))",
        ).first
        if with_inputs.count() and with_inputs.is_visible():
            return with_inputs
    except Exception:
        pass
    try:
        ancestor = anchor.locator(
            "xpath=ancestor::*[.//label or .//input][position()<=4]",
        ).last
        if ancestor.count() and ancestor.is_visible():
            return ancestor
    except Exception:
        pass
    return anchor


def _input_value_empty_or_masked(value: str) -> bool:
    v = (value or "").strip()
    if not v:
        return True
    compact = re.sub(r"\s+", "", v)
    return bool(compact) and all(ch in "xX*" for ch in compact)


def _eneba_opay_identity_fields_visible(page) -> bool:
    scope = _eneba_opay_payment_scope(page)
    try:
        scope_text = (scope.inner_text() or "").lower()
        has_name = bool(re.search(r"\bname\b|first name", scope_text))
        has_surname = "surname" in scope_text or "last name" in scope_text
        if has_name and has_surname:
            return True
    except Exception:
        pass
    labels = _visible_label_texts(page)
    if _label_present(labels, ("name", "first name")) and _label_present(
        labels, ("surname", "last name")
    ):
        return True
    if _label_present(labels, ("nin", "national identification")):
        return True
    try:
        text_inputs = scope.locator(
            "input:not([type='radio']):not([type='hidden']):not([type='checkbox'])",
        )
        visible_count = 0
        for index in range(min(text_inputs.count(), 8)):
            if text_inputs.nth(index).is_visible():
                visible_count += 1
        if visible_count >= 2:
            return True
        return _visible_first(
            scope.locator("input[maxlength='11'], input[name*='nin' i], input[id*='nin' i]"),
        ) is not None
    except Exception:
        return False


def _wait_for_eneba_opay_identity_fields(page, timeout_ms: int = 25000) -> bool:
    """Wait for OPay identity inputs on the payment page (after OPay is expanded)."""
    page = _resolve_eneba_page(page)
    deadline = time.monotonic() + (timeout_ms / 1000.0)
    while time.monotonic() < deadline:
        page = _resolve_eneba_page(page)
        if _eneba_opay_identity_fields_visible(page):
            return True
        if not _eneba_opay_is_selected(page):
            page.wait_for_timeout(400)
            continue
        page.wait_for_timeout(500)
    return _eneba_opay_identity_fields_visible(page)


def _eneba_opay_identity_field_specs(page) -> list[dict]:
    first, last, nin = _eneba_checkout_identity()
    scope = _eneba_opay_payment_scope(page)
    labels = _visible_label_texts(page)
    specs: list[dict] = []
    if first:
        specs.append(
            {
                "field_key": "name",
                "labels": ("Name", "First name"),
                "value": first,
                "scope": scope,
                "required_prefixes": ("name", "first name"),
                "fallback_locators": (
                    scope.locator("input[name*='name' i]:not([name*='surname' i])"),
                    scope.locator("input[name*='first' i]"),
                    scope.locator("input[id*='name' i]:not([id*='surname' i])"),
                    scope.locator("input[placeholder*='name' i]"),
                    page.locator(
                        "#payment-dlocal_opay_wallet ~ * input, #payment-opay input",
                    ).nth(0),
                ),
            },
        )
    if last:
        specs.append(
            {
                "field_key": "surname",
                "labels": ("Surname", "Last name", "Last Name"),
                "value": last,
                "scope": scope,
                "required_prefixes": ("surname", "last name"),
                "fallback_locators": (
                    scope.locator("input[name*='surname' i]"),
                    scope.locator("input[name*='last' i]"),
                    scope.locator("input[id*='surname' i]"),
                    scope.locator("input[placeholder*='surname' i]"),
                    scope.locator("input[aria-label*='surname' i]"),
                    page.locator("input[name*='surname' i]"),
                    page.locator("input[name*='last' i]"),
                ),
            },
        )
    nin_visible = _label_present(labels, ("nin", "national identification"))
    if not nin_visible:
        try:
            nin_visible = (
                _visible_first(
                    scope.locator(
                        "input[maxlength='11'], input[name*='nin' i], input[id*='nin' i]",
                    ),
                )
                is not None
            )
        except Exception:
            nin_visible = False
    if nin_visible:
        if len(nin) != 11:
            log_event("eneba opay nin required but not configured")
            return []
        specs.append(
            {
                "field_key": "nin",
                "labels": (
                    "NIN (National Identification Number)",
                    "NIN",
                    "National Identification Number",
                ),
                "value": nin,
                "scope": scope,
                "required_prefixes": ("nin", "national identification"),
                "fallback_locators": (
                    scope.locator("input[name*='nin' i]"),
                    scope.locator("input[id*='nin' i]"),
                    scope.locator("input[placeholder*='nin' i]"),
                    scope.locator("input[maxlength='11']"),
                    page.locator("input[name*='nin' i]"),
                    page.locator("input[maxlength='11']"),
                ),
            },
        )
    return specs


def _eneba_opay_identity_satisfied(page) -> bool:
    """True when required OPay identity inputs hold configured values (not empty / masked)."""
    page = _resolve_eneba_page(page)
    if not _eneba_on_checkout_path(page) or not _eneba_opay_is_selected(page):
        return True
    first, last, nin = _eneba_checkout_identity()
    if not _eneba_opay_identity_fields_visible(page):
        if (first or last or nin) and _eneba_on_checkout_path(page):
            labels = _visible_label_texts(page)
            if _label_present(labels, ("name", "first name")) and _label_present(
                labels, ("surname", "last name")
            ):
                return False
        return True
    labels = _visible_label_texts(page)

    def _field_ok(
        field_key: str,
        label_tuple: tuple[str, ...],
        expected: str,
        prefixes: tuple[str, ...],
    ) -> bool:
        if not expected or not _label_present(labels, prefixes):
            return True
        target = _find_eneba_opay_identity_input(page, field_key)
        if target is None:
            target = _find_labeled(page, label_tuple, "")
        if target is None:
            return False
        try:
            current = (target.input_value() or "").strip()
        except Exception:
            return False
        if _input_value_empty_or_masked(current):
            return False
        return _input_value_matches(target, expected)

    if not _field_ok("name", ("Name", "First name"), first, ("name", "first name")):
        return False
    if not _field_ok("surname", ("Surname", "Last name", "Last Name"), last, ("surname", "last name")):
        return False
    if _label_present(labels, ("nin", "national identification")) or len(nin) == 11:
        target = _find_eneba_opay_identity_input(page, "nin")
        if target is None and _label_present(labels, ("nin", "national identification")):
            return False
        if target is not None:
            try:
                current = (target.input_value() or "").strip()
            except Exception:
                return False
            if _input_value_empty_or_masked(current) or not _input_value_matches(target, nin):
                return False
    return True


def _fill_eneba_opay_identity_fields(page) -> bool:
    page = _resolve_eneba_page(page)
    if not _eneba_opay_is_selected(page):
        log_event("eneba opay identity skipped opay not selected")
        return False
    if not _wait_for_eneba_opay_identity_fields(page, timeout_ms=25000):
        log_event("eneba opay identity fields not visible")
        return False
    specs = _eneba_opay_identity_field_specs(page)
    if not specs:
        if _eneba_opay_identity_fields_visible(page):
            log_event("eneba opay identity not configured")
            return False
        return True
    labels = _visible_label_texts(page)
    for _ in range(3):
        if not _fill_missing_labeled_fields(page, specs):
            if _label_present(labels, ("name", "first name")):
                log_event("eneba opay name not filled")
            if _label_present(labels, ("surname", "last name")):
                log_event("eneba opay surname not filled")
            if _label_present(labels, ("nin", "national identification")):
                log_event("eneba opay nin field not filled")
        for spec in specs:
            value = (spec.get("value") or "").strip()
            if not value:
                continue
            scope = spec.get("scope") or page
            field_key = spec.get("field_key")
            if field_key:
                target = _find_eneba_opay_identity_input(page, field_key)
            else:
                target = _find_labeled_in_scope(scope, spec["labels"])
            if target is None:
                for loc in spec.get("fallback_locators") or ():
                    try:
                        target = _visible_usable_opay_text_input(
                            loc,
                            allow_mask_placeholder=field_key == "nin",
                        )
                        if target is None:
                            target = _visible_first(loc)
                    except Exception:
                        target = None
                    if target is not None:
                        break
            if target is not None and not _input_value_matches(target, value):
                if not _ensure_input_value(target, value):
                    log_event("eneba opay identity verify refill failed")
        if _eneba_opay_identity_satisfied(page):
            log_event("eneba opay identity filled")
            return True
        labels = _visible_label_texts(page)
        specs = _eneba_opay_identity_field_specs(page)
        page.wait_for_timeout(600)
    log_event("eneba opay identity verify failed")
    return False


def _on_opay_hosted_page(page) -> bool:
    url = (page.url or "").lower()
    if "opay" in url and "eneba.com" not in url:
        return True
    text = _body_text(page).lower()
    # Hosted login form (not the Eneba radio label).
    if "merchant" in text and "eneba" in text and "phone number" in text:
        return True
    return False


def _opay_needs_otp(page) -> bool:
    if not _on_opay_hosted_page(page):
        return False
    text = _body_text(page).lower()
    return any(
        phrase in text
        for phrase in ("one-time password", "verification code", "enter otp", "enter code", "sms code", "6-digit code")
    )


def _try_submit_opay_otp(page) -> bool:
    """Fill an OTP from the configured provider (SMS forwarder) and submit.

    Returns False when no provider code is available, so the caller keeps the
    existing manual 3-D-Secure pause. Wiring SMS later only needs to populate
    SUPPLY_OTP_CODE / SUPPLY_OTP_FILE (see app.supply.otp).
    """
    from app.supply.otp import get_otp_provider

    code = get_otp_provider().current_code()
    if not code:
        return False
    box = _find_labeled(
        page,
        ("OTP", "One-time password", "Verification code", "Code", "Enter code"),
        "input[name*='otp' i], input[id*='otp' i], input[name*='code' i], "
        "input[inputmode='numeric'][maxlength='6'], input[maxlength='6']",
    )
    if box is None:
        return False
    if not _ensure_input_value(box, code):
        return False
    for label in ("Verify", "Submit", "Continue", "Confirm", "Next", "Pay"):
        target = _visible_first(page.get_by_role("button", name=label))
        if target is not None and _safe_click(target):
            page.wait_for_timeout(2000)
            log_event("opay otp submitted from provider")
            return True
    return False


def _opay_click_pay_now(page) -> bool:
    """OPay hosted confirmation step: authorize the wallet debit with the green Pay Now."""
    candidates = (
        _visible_first(page.get_by_role("button", name=re.compile(r"^pay now$", re.I))),
        _visible_first(page.get_by_role("button", name=re.compile(r"pay now", re.I))),
        _visible_first(
            page.locator("button, a, [role='button']").filter(has_text=re.compile(r"pay now", re.I))
        ),
    )
    for target in candidates:
        if target is not None and _safe_click(target):
            log_event("opay pay now clicked")
            page.wait_for_timeout(2500)
            return True
    return False


def _submit_opay_login(page) -> bool:
    phone = _normalize_opay_phone(settings.FULFILLMENT_OPAY_PHONE)
    password = (settings.FULFILLMENT_OPAY_PASSWORD or "").strip()
    if not phone or not password:
        return False
    phone_box = _find_labeled(
        page,
        ("Phone Number", "Phone", "Mobile number", "Mobile"),
        "input[type='tel'], input[name*='phone' i], input[placeholder*='phone' i], input[inputmode='tel']",
    )
    if phone_box is None:
        return False
    local = phone
    if not _type_secret(phone_box, local):
        return False
    try:
        entered = re.sub(r"\D", "", phone_box.input_value() or "")
    except Exception:
        entered = ""
    if len(entered) < 10:
        if not _type_secret(phone_box, f"+234{local}"):
            return False
    pwd_box = _find_labeled(
        page,
        ("Password", "PIN", "Enter Password"),
        "input[type='password'], input[inputmode='numeric'][maxlength='6']",
    )
    if pwd_box is None:
        return False
    if not _type_secret(pwd_box, password):
        return False
    for label in ("Next", "Pay", "Continue", "Login", "Log in"):
        target = _visible_first(page.get_by_role("button", name=label))
        if target is not None and _safe_click(target):
            page.wait_for_timeout(2000)
            log_event("opay login submitted")
            return True
    return _click_continue(page)


def _eneba_order_ref(page) -> str | None:
    """Read the Eneba order number from a checkout-success page (e.g. #o-bne833y)."""
    try:
        text = _body_text(page)
    except Exception:
        return None
    # Accept "#o-bne833y", "order #o-bne833y" and "order o-bne833y".
    m = re.search(r"(?:#\s*|order\s+#?\s*)(o-[a-z0-9]{3,})", text, re.I)
    return m.group(1).lower() if m else None


def _eneba_paid_result(
    email_confirmed: bool,
    billing_saved: bool,
    state_utah: bool,
    code: str,
    *,
    payment: str = "card",
    page=None,
) -> PurchaseResult:
    extra = {"codes": [code]} if code else {}
    if payment == "opay":
        detail = (
            f"opay email_confirmed={int(email_confirmed)} opay_submitted=1 "
            f"key_read={int(bool(code))}"
        )
    else:
        detail = (
            f"card email_confirmed={int(email_confirmed)} billing_save={int(billing_saved)} "
            f"card_accepted=1 state_utah={int(state_utah)} key_read={int(bool(code))}"
        )
    ref = _eneba_order_ref(page) if page is not None else None
    return PurchaseResult("paid", supplier_order_ref=ref, detail=detail, extra=extra)


def _eneba_finish_payment_opay(page) -> PurchaseResult:
    """OPay Wallet on Eneba: identity fields, email modal, hosted OPay login, then key reveal."""
    email_confirmed = False
    opay_selected = False
    identity_filled = False
    allow_continue = True
    payment_logged = False
    payment_submitted = False
    opay_login_sent = False
    force_opay = _fulfillment_payment_method() == "opay"
    for step in range(30):
        page = _resolve_eneba_page(page)
        _dismiss_overlays(page)
        if _page_is_eneba_reveal(page) and not payment_submitted:
            log_event("left reveal page alone")
            return PurchaseResult("failed", detail="reveal_page_left_alone")
        if payment_submitted and (
            _eneba_processing(page) or _eneba_paid(page) or _page_is_eneba_reveal(page)
        ):
            code = _eneba_collect_key(page)
            return _eneba_paid_result(email_confirmed, False, False, code, payment="opay", page=page)
        if _eneba_on_cart_step(page):
            if not _eneba_force_quantity_one(page):
                return PurchaseResult("failed", detail="quantity_adjust_failed")
            if not _fill_eneba_cart_email(page):
                return PurchaseResult("failed", detail="cart_email_not_filled")
            if not _click_proceed_to_checkout(page):
                return PurchaseResult("failed", detail="proceed_not_clicked")
            for _ in range(20):
                if not _eneba_on_cart_step(page):
                    break
                page.wait_for_timeout(500)
            if _eneba_on_cart_step(page):
                return PurchaseResult("failed", detail="still_on_cart")
            log_event("eneba left cart")
            continue
        if _on_opay_hosted_page(page):
            if _opay_needs_otp(page):
                if _try_submit_opay_otp(page):
                    continue
                log_event("opay otp step")
                return PurchaseResult("needs_3ds", detail="opay_otp")
            if _opay_click_pay_now(page):
                opay_login_sent = True
                payment_submitted = True
                page.wait_for_timeout(2000)
                continue
            if not opay_login_sent:
                if not _submit_opay_login(page):
                    return PurchaseResult("failed", detail="opay_login_not_submitted labels=" + _visible_labels(page))
                opay_login_sent = True
                page.wait_for_timeout(2500)
                if _opay_needs_otp(page):
                    if _try_submit_opay_otp(page):
                        continue
                    log_event("opay otp step")
                    return PurchaseResult("needs_3ds", detail="opay_otp")
                continue
            if _eneba_paid(page) or _page_is_eneba_reveal(page):
                payment_submitted = True
                continue
            page.wait_for_timeout(1000)
            continue
        if not payment_logged and (_eneba_opay_visible(page) or _eneba_on_checkout_path(page)):
            payment_logged = True
            log_event("eneba opay payment step")
        if force_opay and _eneba_on_checkout_path(page) and not _eneba_opay_is_selected(page):
            opay_selected = False
            allow_continue = False
        if _eneba_paid(page) and payment_submitted:
            code = _eneba_collect_key(page)
            return _eneba_paid_result(email_confirmed, False, False, code, payment="opay", page=page)
        if _eneba_paid(page):
            log_event("left existing paid page alone")
            return PurchaseResult("failed", detail="existing_paid_page_left_alone")
        if _payment_declined(page):
            return PurchaseResult("failed", detail="payment_declined")
        if _email_dialog_open(page):
            if not _confirm_email_dialog(page):
                return PurchaseResult("failed", detail="email_dialog_confirm_failed labels=" + _visible_labels(page))
            email_confirmed = True
            allow_continue = True
            continue
        if not opay_selected or not _eneba_opay_is_selected(page):
            opay_selected = False
            if not _select_eneba_opay(page):
                if step > 14:
                    return PurchaseResult(
                        "failed",
                        detail="opay_method_not_selected paypal="
                        + str(int(_eneba_paypal_is_selected(page)))
                        + " labels="
                        + _visible_labels(page),
                    )
                page.wait_for_timeout(800)
                continue
            if not _eneba_opay_is_selected(page):
                page.wait_for_timeout(800)
                continue
            opay_selected = True
            allow_continue = True
            page.wait_for_timeout(800)
        if _eneba_paypal_is_selected(page) and not _eneba_opay_is_selected(page):
            opay_selected = False
            allow_continue = False
            identity_filled = False
            continue
        if _eneba_opay_is_selected(page) and _eneba_opay_identity_fields_visible(page):
            if not _eneba_opay_identity_satisfied(page):
                if not _fill_eneba_opay_identity_fields(page):
                    if step > 22:
                        return PurchaseResult(
                            "failed",
                            detail="opay_identity_not_filled labels=" + _visible_labels(page),
                        )
                    page.wait_for_timeout(1000)
                    continue
                if not _eneba_opay_identity_satisfied(page):
                    if step > 22:
                        return PurchaseResult(
                            "failed",
                            detail="opay_identity_not_filled labels=" + _visible_labels(page),
                        )
                    page.wait_for_timeout(1000)
                    continue
            identity_filled = True
        elif (
            _eneba_opay_is_selected(page)
            and step > 10
            and not _eneba_opay_identity_fields_visible(page)
        ):
            identity_filled = True
        identity_ready = _eneba_opay_identity_satisfied(page) or (
            identity_filled and not _eneba_opay_identity_fields_visible(page)
        )
        if (
            _payment_continue_visible(page)
            and identity_ready
            and _eneba_on_checkout_path(page)
            and (_eneba_opay_is_selected(page) or _eneba_opay_identity_fields_visible(page))
        ):
            opay_selected = True
            identity_filled = True
            allow_continue = True
        ready_to_continue = (
            opay_selected
            and _eneba_opay_is_selected(page)
            and identity_filled
            and identity_ready
        ) or (
            _payment_continue_visible(page)
            and identity_ready
            and _eneba_opay_is_selected(page)
        )
        if ready_to_continue and allow_continue and not payment_submitted:
            if _eneba_read_quantity(page) not in (None, 1):
                if not _eneba_force_quantity_one(page):
                    if step > 20:
                        return PurchaseResult("failed", detail="quantity_adjust_failed")
                    page.wait_for_timeout(800)
                    continue
            if not _eneba_force_quantity_one(page):
                return PurchaseResult("failed", detail="quantity_adjust_failed")
            qty_now = _eneba_read_quantity(page)
            if qty_now is not None and qty_now != 1:
                if step > 20:
                    return PurchaseResult("failed", detail="quantity_adjust_failed")
                page.wait_for_timeout(800)
                continue
            _dismiss_overlays(page)
            page.wait_for_timeout(400)
            action = "missing"
            for _ in range(4):
                _dismiss_overlays(page)
                action = _click_eneba_opay_payment_button(page)
                if action == "clicked":
                    break
                if action in ("blocked", "disabled"):
                    page.wait_for_timeout(600)
                    continue
                page.wait_for_timeout(400)
            if action != "clicked":
                log_event("eneba opay continue action=" + str(action))
            if action == "wrong_method":
                opay_selected = False
                allow_continue = False
                continue
            if action == "clicked":
                allow_continue = False
                page.wait_for_timeout(1500)
                page = _resolve_eneba_page(page)
                if not _handle_post_continue_email(page, timeout_ms=15000):
                    page = _resolve_eneba_page(page)
                    return PurchaseResult(
                        "failed",
                        detail="email_dialog_confirm_failed labels=" + _visible_labels(page),
                    )
                email_confirmed = True
                payment_submitted = True
                page = _resolve_eneba_page(page)
                page.wait_for_timeout(2000)
                try:
                    page.wait_for_url("**opay**", timeout=20000)
                except Exception:
                    pass
                page = _resolve_eneba_page(page)
                continue
            if action in ("blocked", "disabled", "missing"):
                page.wait_for_timeout(800)
                continue
            if step > 22:
                return PurchaseResult("failed", detail="continue_not_found labels=" + _visible_labels(page))
        page.wait_for_timeout(800)
    if _opay_needs_otp(page):
        return PurchaseResult("needs_3ds", detail="opay_otp")
    if payment_submitted and (_eneba_paid(page) or _eneba_processing(page) or _on_opay_hosted_page(page)):
        if _on_opay_hosted_page(page) and not opay_login_sent:
            return PurchaseResult("failed", detail="opay_login_incomplete")
        code = _eneba_collect_key(page)
        return _eneba_paid_result(email_confirmed, False, False, code, payment="opay", page=page)
    return PurchaseResult(
        "failed",
        detail=(
            f"eneba_opay_incomplete email_confirmed={int(email_confirmed)} "
            f"opay_selected={int(opay_selected)} identity_filled={int(identity_filled)} "
            f"identity_ok={int(_eneba_opay_identity_satisfied(page))} "
            f"qty={_eneba_read_quantity(page)} labels={_visible_labels(page)}"
        ),
    )


def _eneba_finish_payment(page, pan: str, exp: str, cvc: str, name: str) -> PurchaseResult:
    """Site wallet (if funded), then email confirm, card, US billing, Save, Continue."""
    if _stop_before_pay():
        log_event("eneba finish payment blocked (SUPPLY_STOP_BEFORE_PAY)")
        return PurchaseResult("failed", detail="dry_run_eneba_total_captured")
    card_state = "unseen"
    email_confirmed = False
    billing_saved = False
    billing_filled = False
    state_utah = False
    allow_continue = True
    payment_logged = False
    payment_submitted = False

    # Site wallet first, but only when it actually holds a balance. A zero
    # balance must fall through to the card instead of dead-ending here.
    if _site_wallet_available(page):
        page = _resolve_eneba_page(page)
        _dismiss_overlays(page)
        if _select_method(page, ("Eneba Wallet", "Wallet", "Balance")):
            balance, needed = _wallet_balance_and_total(page)
            if balance and needed:
                try:
                    if float(balance.replace(",", "")) < float(needed.replace(",", "")):
                        log_event(f"wallet insufficient balance={balance} needed={needed}")
                        return PurchaseResult(
                            "failed",
                            detail="wallet_insufficient",
                            extra={"balance": balance, "needed": needed},
                        )
                except ValueError:
                    pass
            _click_continue(page)
            page.wait_for_timeout(2500)
            if any(w in _body_text(page).lower() for w in ("3-d secure", "3d secure", "verify your card")):
                return PurchaseResult("needs_3ds", detail="bank authentication page")
            if _looks_paid(page):
                return PurchaseResult("paid", detail="wallet")
            pending = _body_text(page).lower()
            if "/checkout" not in (page.url or "") or any(
                w in pending for w in ("processing", "please wait", "do not close")
            ):
                return PurchaseResult("failed", detail="wallet_submitted_unconfirmed")

    for step in range(16):
        page = _resolve_eneba_page(page)
        _dismiss_overlays(page)
        if _page_is_eneba_reveal(page) and not payment_submitted:
            log_event("left reveal page alone")
            return PurchaseResult("failed", detail="reveal_page_left_alone")
        if payment_submitted and (_eneba_processing(page) or _eneba_paid(page) or _page_is_eneba_reveal(page)):
            code = _eneba_collect_key(page)
            return _eneba_paid_result(email_confirmed, billing_saved, state_utah, code, page=page)
        if _eneba_on_cart_step(page):
            if not _eneba_force_quantity_one(page):
                return PurchaseResult("failed", detail="quantity_adjust_failed")
            if not _fill_eneba_cart_email(page):
                return PurchaseResult("failed", detail="cart_email_not_filled")
            if not _click_proceed_to_checkout(page):
                return PurchaseResult("failed", detail="proceed_not_clicked")
            for _ in range(20):
                if not _eneba_on_cart_step(page):
                    break
                page.wait_for_timeout(500)
            if _eneba_on_cart_step(page):
                return PurchaseResult("failed", detail="still_on_cart")
            log_event("eneba left cart")
            continue
        if not payment_logged and (
            _card_number_visible(page)
            or _billing_form_visible(page)
            or "credit or debit card" in _body_text(page).lower()
        ):
            payment_logged = True
            log_event("eneba payment step")
        if _has_3ds(page):
            log_event("eneba 3ds")
            if not _wait_for_3ds_approval(page, timeout_s=300):
                return PurchaseResult("needs_3ds", detail="bank authentication page")
            code = _eneba_collect_key(page)
            return _eneba_paid_result(email_confirmed, billing_saved, state_utah, code, page=page)
        if _eneba_paid(page) and payment_submitted:
            code = _eneba_collect_key(page)
            return _eneba_paid_result(email_confirmed, billing_saved, state_utah, code, page=page)
        if _eneba_paid(page):
            log_event("left existing paid page alone")
            return PurchaseResult("failed", detail="existing_paid_page_left_alone")
        if _payment_declined(page):
            return PurchaseResult("failed", detail="payment_declined")
        if _email_dialog_open(page):
            if not _confirm_email_dialog(page):
                return PurchaseResult("failed", detail="email_dialog_confirm_failed labels=" + _visible_labels(page))
            email_confirmed = True
            allow_continue = True
            continue
        if _card_number_visible(page) and card_state != "accepted":
            card_state = _fill_eneba_card(page, pan, exp, cvc, name)
            if card_state == "rejected":
                return PurchaseResult("failed", detail="card_number_rejected")
            if card_state != "accepted":
                if step < 6:
                    card_state = "unseen"
                    page.wait_for_timeout(1000)
                    continue
                return PurchaseResult("failed", detail="card_fields_missing labels=" + _visible_labels(page))
            continue
        if _billing_form_visible(page):
            filled = _eneba_fill_billing(page)
            if filled.startswith("missing:"):
                return PurchaseResult("failed", detail=filled + " labels=" + _visible_labels(page))
            billing_filled = True
            state_utah = state_utah or "state_utah=1" in filled
            if _billing_dialog_open(page):
                if _click_billing_save(page):
                    billing_saved = True
                    allow_continue = True
                    continue
                return PurchaseResult("failed", detail="billing_save_not_clicked labels=" + _visible_labels(page))
        elif not _billing_summary_ok(page) and "billing details" in _body_text(page).lower() and step < 8:
            details = _visible_first(page.get_by_text("Billing details", exact=False))
            if details is not None:
                _safe_click(details)
                page.wait_for_timeout(600)
                continue
        if card_state == "unseen":
            if _eneba_on_cart_step(page):
                continue
            try:
                page.mouse.wheel(0, 1400)
            except Exception:
                pass
            _select_eneba_card(page)
            page.wait_for_timeout(900)
            if step > 12:
                return PurchaseResult("failed", detail="card_fields_missing labels=" + _visible_labels(page))
            continue
        if card_state == "accepted" and _card_number_visible(page) and not _card_still_typed(page):
            card_state = "unseen"
            continue
        billing_ready = (
            _billing_summary_ok(page)
            or billing_filled
            or billing_saved
            or (card_state == "accepted" and not _billing_form_visible(page))
        )
        if card_state == "accepted" and billing_ready and allow_continue:
            if not _eneba_force_quantity_one(page):
                return PurchaseResult("failed", detail="quantity_adjust_failed")
            action = _click_order_continue(page)
            if action == "clicked":
                allow_continue = False
                payment_submitted = True
                page.wait_for_timeout(2500)
                continue
            if action == "blocked":
                page.wait_for_timeout(500)
                continue
            if action == "disabled":
                page.wait_for_timeout(2500)
                action = _click_order_continue(page)
                if action == "clicked":
                    allow_continue = False
                    payment_submitted = True
                    page.wait_for_timeout(2500)
                    continue
                if action != "disabled":
                    return PurchaseResult("failed", detail="continue_not_found labels=" + _visible_labels(page))
                return PurchaseResult(
                    "failed",
                    detail="continue_disabled empty=" + _empty_required_labels(page) + " labels=" + _visible_labels(page),
                )
            return PurchaseResult("failed", detail="continue_not_found labels=" + _visible_labels(page))
        page.wait_for_timeout(800)
    if _has_3ds(page):
        if _wait_for_3ds_approval(page, timeout_s=120):
            code = _eneba_collect_key(page)
            return _eneba_paid_result(email_confirmed, billing_saved, state_utah, code, page=page)
        return PurchaseResult("needs_3ds", detail="bank authentication page")
    if payment_submitted and (_eneba_paid(page) or _eneba_processing(page)):
        code = _eneba_collect_key(page)
        return _eneba_paid_result(email_confirmed, billing_saved, state_utah, code, page=page)
    if _page_is_eneba_reveal(page) or _eneba_paid(page):
        log_event("left reveal page alone")
        return PurchaseResult("failed", detail="reveal_page_left_alone")
    return PurchaseResult(
        "failed",
        detail=(
            f"eneba_checkout_incomplete email_confirmed={int(email_confirmed)} "
            f"billing_save={int(billing_saved)} card_accepted={int(card_state == 'accepted')} "
            f"state_utah={int(state_utah)} "
            f"labels={_visible_labels(page)}"
        ),
    )


_US_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}


def _save_billing_modal(page) -> bool:
    """Save the Eneba billing dialog. A state that is not in its US list is not guessed."""
    modal = page.locator(".ReactModal__Content")
    if not modal.count():
        return True
    postal = (settings.FULFILLMENT_BILLING_POSTAL_CODE or "").strip()
    state = (settings.FULFILLMENT_BILLING_STATE or "").strip()
    zip_box = modal.locator("input[placeholder*='ZIP' i]")
    if zip_box.count() and postal:
        zip_box.first.fill(postal)
    wanted = state.lower()
    code = _US_STATES.get(wanted, state.upper() if len(state) == 2 else "")
    name = next((item for item, abbr in _US_STATES.items() if abbr == code), wanted)
    control = modal.locator(".react-select__placeholder", has_text="State")
    if control.count():
        control.first.click(timeout=4000, force=True)
        page.wait_for_timeout(400)
    picked = page.evaluate(
        """(name) => {
          const want = (name || "").toLowerCase();
          const opts = [...document.querySelectorAll("[id*='react-select'][id*='option']")];
          const el = opts.find((opt) => (opt.textContent || "").trim().toLowerCase() === want);
          if (!el) return false;
          el.click();
          return true;
        }""",
        name,
    )
    if not picked:
        log_event("eneba billing state is not in the US list")
        return False
    save = modal.get_by_text("Save", exact=True)
    if save.count():
        save.first.click(timeout=4000, force=True)
        page.wait_for_timeout(800)
    return page.locator(".ReactModal__Content").count() == 0


def _prepare_eneba_billing(page) -> None:
    """ZIP plus the visible state dropdown. The hidden state input is not the control."""
    postal = (settings.FULFILLMENT_BILLING_POSTAL_CODE or "").strip()
    state = (settings.FULFILLMENT_BILLING_STATE or "").strip()
    if postal:
        zip_box = _visible_first(page.locator("input[placeholder*='ZIP' i], input[autocomplete*='postal-code' i]"))
        if zip_box is not None:
            zip_box.fill(postal)
    if not state:
        return
    control = page.locator(".react-select__control").filter(has_text="Select State")
    if not control.count():
        control = page.locator(".react-select__placeholder", has_text="State")
    if not control.count():
        return
    try:
        control.first.click(timeout=4000, force=True)
    except Exception:
        return
    typed = page.evaluate(
        """(state) => {
          const input = document.querySelector("input[id*='react-select']");
          if (!input) return "no-input";
          input.focus();
          const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
          setter.call(input, state);
          input.dispatchEvent(new Event("input", {bubbles: true}));
          return "typed";
        }""",
        state,
    )
    page.wait_for_timeout(500)
    picked = page.evaluate(
        """(state) => {
          const want = state.toLowerCase();
          const opts = [...document.querySelectorAll("[id*='react-select'][id*='option']")];
          const el = opts.find((opt) => (opt.textContent || "").toLowerCase().includes(want));
          if (!el) return opts.length;
          el.click();
          return -1;
        }""",
        state,
    )
    if picked != -1:
        page.keyboard.press("Enter")
    log_event(f"eneba billing state typed={typed} picked={picked}")


def _select_card_for_store(page, store_id: str) -> bool:
    if store_id == "instant_gaming":
        for loc in (
            page.get_by_text("Card", exact=True),
            page.locator("label").filter(has_text=re.compile(r"^card$", re.I)),
            page.locator("[class*='payment'] >> text=Card"),
        ):
            target = _visible_first(loc)
            if target is not None and _safe_click(target):
                for _ in range(16):
                    if any("adyen.com" in (f.url or "") for f in page.frames):
                        page.wait_for_timeout(500)
                        return True
                    page.wait_for_timeout(400)
                return True
    labels = _STORE_CARD_LABELS.get(
        store_id, ("Credit or debit card", "Debit or credit card", "Card")
    )
    if _select_method(page, labels):
        return True
    if store_id == "cdkeys":
        for sel in (
            'input[type="radio"][id*="moneybookers"]',
            'input[type="radio"][value*="stripe"]',
            'input[type="radio"][value*="card"]',
            'label:has-text("Credit") input[type="radio"]',
        ):
            target = _visible_first(page.locator(sel))
            if target is not None:
                try:
                    target.click(timeout=3000, force=True)
                    page.wait_for_timeout(800)
                    return True
                except Exception:
                    continue
    return _click_named(page, labels)


def _submit_card_payment(page, store_id: str) -> bool:
    pay_labels = ("Pay", "Pay now", "Complete order", "Place order", "Buy now", "Submit")
    if store_id == "instant_gaming":
        pay_labels = ("Pay", "Pay now") + pay_labels
    if store_id == "cdkeys":
        pay_labels = ("Confirm order", "Submit", "Pay now") + pay_labels
    if _click_named(page, pay_labels):
        return True
    # Generic fallbacks: some stores render the pay CTA as a div/a, not a <button>.
    for sel in (
        ".pay-button",
        ".payment-platform-submit button",
        ".payment-platform-submit",
        "#buy-card-form .pay-button",
        "a.pay-button",
    ):
        target = _visible_first(page.locator(sel))
        if target is not None and _safe_click(target):
            return True
    try:
        page.locator("form").first.evaluate("f => f.submit()")
        return True
    except Exception:
        pass
    return _click_continue(page)


def _select_method(page, labels: tuple[str, ...]) -> bool:
    for label in labels:
        low = label.lower()
        css = None
        if "wallet" in low and "opay" not in low:
            css = "#payment-wallet"
        elif "opay" in low:
            for css in ("#payment-dlocal_opay_wallet", "#payment-opay"):
                if page.locator(css).count():
                    try:
                        page.locator(css).click(timeout=5000, force=True)
                        page.wait_for_timeout(800)
                        return True
                    except Exception:
                        pass
            css = None
        elif "credit or debit" in low or low == "card":
            css = "#payment-payrails_card_us"
        if css and page.locator(css).count():
            try:
                page.locator(css).click(timeout=5000, force=True)
                page.wait_for_timeout(800)
                return True
            except Exception:
                pass
        target = _visible_first(page.get_by_role("button", name=label))
        if target is None:
            target = _visible_first(page.get_by_text(label, exact=False))
        if target is None:
            continue
        try:
            target.click(timeout=4000, force=True)
            page.wait_for_timeout(800)
            return True
        except Exception:
            continue
    return False


def _click_continue(page) -> bool:
    target = _visible_first(page.get_by_role("button", name="Continue"))
    if target is None:
        target = _visible_first(page.get_by_text("Continue", exact=True))
    if target is None:
        target = _visible_first(page.get_by_role("button", name="Pay now"))
    if target is None:
        return False
    try:
        target.click(timeout=8000, force=True)
        return True
    except Exception:
        return False


def _first_in_frames(page, selector: str):
    for frame in page.frames:
        loc = frame.locator(selector)
        target = _visible_first(loc)
        if target is not None:
            return target
    return None


def _fill_adyen_card(page, pan: str, exp: str, cvc: str, name: str) -> bool:
    """Adyen secured fields: the card/expiry/cvv iframes load lazily (they sit at
    about:blank until focused), so frame_locator(...).fill() never finds them.
    The working method is click the iframe, then type into it."""
    digits = re.sub(r"[\s\-]", "", pan or "")
    if not digits:
        return False
    try:
        page.locator("iframe[title='Iframe for card number']").first.click(timeout=6000)
        page.wait_for_timeout(600)
        page.keyboard.type(digits, delay=30)
        page.locator("iframe[title='Iframe for expiry date']").first.click(timeout=6000)
        page.wait_for_timeout(600)
        page.keyboard.type((exp or "").strip(), delay=30)
        page.locator("iframe[title='Iframe for security code']").first.click(timeout=6000)
        page.wait_for_timeout(600)
        page.keyboard.type((cvc or "").strip(), delay=30)
    except Exception as exc:
        log_event("adyen fill failed " + type(exc).__name__)
        return False
    name_box = _first_in_frames(
        page, "input[autocomplete='cc-name'], input[name='holderName'], input[name='name']"
    )
    if name_box is not None and name:
        try:
            name_box.fill(name)
        except Exception:
            pass
    return True


def _fill_hipay_card(page, pan: str, exp: str, cvc: str, name: str) -> bool:
    """HiPay hosted fields (instant-gaming): visible inputs with hipay_* ids."""
    digits = re.sub(r"[\s\-]", "", pan or "")
    if not digits:
        return False
    fields = (
        ("#hipay_cardnumber", digits),
        ("#hipay_expirydate", (exp or "").strip()),
        ("#hipay_cvv", (cvc or "").strip()),
    )
    for sel, value in fields:
        loc = page.locator(sel)
        if loc.count() == 0:
            log_event("hipay missing " + sel)
            return False
        box = loc.first
        if not _type_secret(box, value):
            try:
                box.fill(value)
            except Exception:
                return False
    if name:
        holder = page.locator("#hipay_cardholder")
        if holder.count():
            _type_secret(holder.first, name)
    log_event("hipay card fields filled")
    return True


def _fill_coda_card(page, pan: str, exp: str, cvc: str, name: str) -> bool:
    """Coda hosted card fields (Recharge): cross-origin iframe, standard cc-* inputs."""
    frame = next((f for f in page.frames if "codapayments" in (f.url or "")), None)
    if frame is None:
        return False
    digits = re.sub(r"[\s\-]", "", pan or "")
    if not digits:
        return False
    for sel, val in (
        ("#card-number__input", digits),
        ("#card-expiry__input", (exp or "").strip()),
        ("#card-security-code__input", (cvc or "").strip()),
        ("#card-holder-name__input", (name or "").strip()),
    ):
        loc = frame.locator(sel)
        if loc.count() == 0:
            log_event("coda missing " + sel)
            return False
        try:
            loc.first.click()
            page.wait_for_timeout(150)
            loc.first.press_sequentially(val, delay=35)
            page.wait_for_timeout(150)
        except Exception:
            return False
    log_event("coda card fields filled")
    return True


def _fill_card(page, pan: str, exp: str, cvc: str, name: str) -> bool:
    # Adyen secured fields (Recharge, Instant-Gaming, …) need click + type.
    if any("adyen.com" in (f.url or "").lower() for f in page.frames) or page.locator(
        "iframe[title*='card number' i]"
    ).count():
        return _fill_adyen_card(page, pan, exp, cvc, name)
    # HiPay hosted fields (instant-gaming).
    if page.locator("#hipay_cardnumber").count():
        return _fill_hipay_card(page, pan, exp, cvc, name)
    # Coda hosted fields (Recharge).
    if any("codapayments" in (f.url or "") for f in page.frames):
        return _fill_coda_card(page, pan, exp, cvc, name)
    number_sel = (
        "input[autocomplete='cc-number'], input[name*='cardnumber'], input[name*='card-number'], "
        "input[placeholder*='card number' i], input[aria-label*='card number' i], input[name='cardNumber']"
    )
    _scroll_scan_page(page)
    pan_box = None
    for wait_ms in (500, 2000, 2500, 3500):
        page.wait_for_timeout(wait_ms)
        if wait_ms > 500:
            _nudge_scroll(page, 420)
        pan_box = _first_in_frames(page, number_sel)
        if pan_box is not None:
            break
    if pan_box is None:
        hosts = []
        for frame in page.frames:
            if not frame.url.startswith("http"):
                continue
            host = frame.url.split("/")[2]
            if host not in hosts:
                hosts.append(host)
        log_event("card fields missing hosts=" + ",".join(hosts[:8]))
        return False
    _scroll_to_element(pan_box)
    pan_box.fill(pan)
    exp_box = _first_in_frames(page, "input[autocomplete='cc-exp'], input[name*='exp'], input[placeholder*='MM' i]")
    if exp_box is not None:
        _scroll_to_element(exp_box)
        exp_box.fill(exp)
    cvc_box = _first_in_frames(page, "input[autocomplete='cc-csc'], input[name*='cvc'], input[name*='cvv'], input[placeholder*='CVC' i]")
    if cvc_box is not None:
        _scroll_to_element(cvc_box)
        cvc_box.fill(cvc)
    name_box = _first_in_frames(page, "input[autocomplete='cc-name']")
    if name_box is not None and name:
        _scroll_to_element(name_box)
        name_box.fill(name)
    return _click_continue(page)


def _on_3ds_page(page) -> bool:
    """True when the page is a bank 3-D Secure / payment-auth step (incl. a blocked ACS)."""
    try:
        url = (page.url or "").lower()
    except Exception:
        url = ""
    if any(
        tok in url
        for tok in (
            "3ds",
            "oppwa",
            "asyncresponse",
            "methodredirect",
            "authenticate",
            "challenge",
            "/acs",
            "bank",
        )
    ):
        return True
    try:
        text = _body_text(page).lower()
    except Exception:
        text = ""
    return any(
        tok in text
        for tok in (
            "3-d secure",
            "3d secure",
            "verify your card",
            "authentication required",
            "authenticate your card",
        )
    )


def _looks_paid(page) -> bool:
    text = (page.inner_text("body") or "").lower()
    return any(w in text for w in ("thank you", "order confirmed", "payment successful", "спасибо"))


def _eneba_read_probe_total(page) -> tuple[float | None, dict[str, tuple[str, float]] | None]:
    breakdown = _read_eneba_cart_breakdown(page)
    rub = _eneba_breakdown_total_rub(breakdown)
    if rub is None:
        rub = _read_checkout_total_rub(page)
    return rub, breakdown


def _eneba_clear_cart_fast(page, buyer: BaseShopBuyer, product_url: str, want_qty: int) -> None:
    cart_url = getattr(buyer, "cart_url", None) or "https://www.eneba.com/checkout/cart"
    wait = _eneba_probe_wait_ms()
    try:
        page.goto(cart_url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(wait)
        cleared = _clear_cart(page)
        if cleared:
            log_event(f"eneba probe cart cleared items={cleared}")
        if _is_cart_like_page(page, buyer.store_id):
            for _ in range(8):
                if not _remove_one_unwanted_cart_row(page, product_url):
                    break
                page.wait_for_timeout(400)
    except Exception as exc:
        log_event(f"eneba probe cart clear skipped {type(exc).__name__}")


def _eneba_probe_begin_clear(page, buyer: BaseShopBuyer, product_url: str, want_qty: int) -> None:
    """Always clear cart before a probe attempt (including retries and stale funnels)."""
    page = _resolve_eneba_page(page)
    if _eneba_should_resume_session(page):
        log_event("eneba probe abandoning stale funnel")
    _eneba_clear_cart_fast(page, buyer, product_url, want_qty)


_ENEBA_PROBE_RETRY_PREFIXES = (
    "checkout_not_reached",
    "cart_line_missing",
    "cart_quantity_adjust_failed",
    "eneba_price_probe_prep_failed",
    "cart_total_not_found",
    "buy_button_not_found",
    "quantity_adjust_failed",
    "bot_wall",
    "purchasable_amount_failed",
    "goto:",
    "probe:",
)


def _eneba_probe_detail_retryable(detail: str | None) -> bool:
    d = (detail or "").strip()
    if not d or d == "dry_run_eneba_total_captured":
        return False
    return any(d == p or d.startswith(p) for p in _ENEBA_PROBE_RETRY_PREFIXES)


def _probe_eneba_cart_price_once(
    page,
    buyer: BaseShopBuyer,
    url: str,
    *,
    quantity: int = 1,
    purchasable_amount: dict | None = None,
) -> PurchaseResult:
    want_qty = max(1, int(quantity or 1))
    wait = _eneba_probe_wait_ms()
    try:
        wanted_host = (urlparse(url).netloc or "").lower()
        if not wanted_host.endswith("eneba.com"):
            return PurchaseResult("failed", detail=f"refused_non_eneba {wanted_host}")
        page = _resolve_eneba_page(page)
        _eneba_probe_begin_clear(page, buyer, url, want_qty)
        open_error = "not_opened"
        for _nav in range(3):
            if _nav:
                log_event(f"eneba probe listing goto retry={_nav + 1}")
                _eneba_probe_begin_clear(page, buyer, url, want_qty)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                open_error = ""
                break
            except Exception as exc:
                open_error = type(exc).__name__
                log_event(f"eneba probe goto failed {open_error}")
        if open_error:
            return PurchaseResult("failed", detail=f"goto:{open_error}")
        page.wait_for_timeout(wait)
        _dismiss_overlays(page)
        if _page_access_blocked(page) and not _wait_past_bot_wall(page):
            return PurchaseResult("failed", detail="bot_wall")
        if _listing_out_of_stock(page, buyer.store_id):
            return PurchaseResult("out_of_stock", detail="listing says out of stock")
        from app.supply.purchasable_amount import apply_purchasable_amount

        if purchasable_amount and not apply_purchasable_amount(page, buyer.store_id, purchasable_amount):
            return PurchaseResult("failed", detail="purchasable_amount_failed")
        page = _resolve_eneba_page(page)
        if not _eneba_force_quantity(page, want_qty):
            return PurchaseResult("failed", detail="quantity_adjust_failed")
        if not _click_eneba_buy_once(page, buyer.buy_button_texts):
            return PurchaseResult("failed", detail="buy_button_not_found")
        _wait_past_bot_wall(page)
        for _ in range(24):
            page = _resolve_eneba_page(page)
            if "/checkout" in (page.url or ""):
                break
            page.wait_for_timeout(400)
        if "/checkout" not in (page.url or "").lower():
            return PurchaseResult("failed", detail=f"checkout_not_reached url={(page.url or '')[:120]}")
        if not _reconcile_cart_lines(page, buyer.store_id, url, want_qty):
            return PurchaseResult("failed", detail="cart_line_missing")
        page = _resolve_eneba_page(page)
        _reach_payment(page, buyer.store_id)
        if not _reconcile_cart_lines(page, buyer.store_id, url, want_qty):
            return PurchaseResult("failed", detail="cart_quantity_adjust_failed")
        if not _eneba_prepare_card_payment_for_price(page, want_qty):
            return PurchaseResult("failed", detail="eneba_price_probe_prep_failed")
        if _card_number_visible(page):
            log_event("eneba probe card iframe visible; not filling")
        total_rub, breakdown = _eneba_read_probe_total(page)
        extra: dict = {}
        if breakdown:
            extra["cart_breakdown"] = {
                k: {"currency": v[0], "amount": v[1]} for k, v in breakdown.items()
            }
        if total_rub is not None:
            extra["checkout_total_rub"] = total_rub
            log_event(f"eneba probe total_rub={total_rub:g}")
            return PurchaseResult(
                "failed",
                detail="dry_run_eneba_total_captured",
                extra=extra,
            )
        return PurchaseResult("failed", detail="cart_total_not_found", extra=extra)
    except Exception as exc:
        msg = f"{type(exc).__name__}:{str(exc)[:160]}"
        log_event(f"eneba probe error {msg}")
        return PurchaseResult("failed", detail=f"probe:{msg}")


def probe_eneba_cart_price(
    page,
    buyer: BaseShopBuyer,
    url: str,
    *,
    quantity: int = 1,
    purchasable_amount: dict | None = None,
) -> PurchaseResult:
    """Eneba cart price probe: clear cart → buy → select card only → read total (no pay, no card fill)."""
    max_attempts = max(1, int(os.environ.get("ENEBA_PROBE_MAX_ATTEMPTS", "2")))
    last = PurchaseResult("failed", detail="probe:not_started")
    for attempt in range(max_attempts):
        if attempt:
            log_event(f"eneba probe full retry attempt={attempt + 1}/{max_attempts}")
        last = _probe_eneba_cart_price_once(
            page,
            buyer,
            url,
            quantity=quantity,
            purchasable_amount=purchasable_amount,
        )
        if not _eneba_probe_detail_retryable(last.detail):
            return last
    return last


def run_eneba_cart_price_batch(
    urls: list[tuple[str, dict | None]],
    *,
    quantity: int = 1,
) -> list[tuple[str, PurchaseResult]]:
    """Reuse one headed CDP browser session for many Eneba cart price probes."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [(u, PurchaseResult("failed", detail="playwright_not_installed")) for u, _ in urls]

    from app.supply.buyers.shops import EnebaBuyer

    buyer = EnebaBuyer()
    store_slot = "eneba"
    if not try_acquire_store_checkout(store_slot):
        return [(u, PurchaseResult("failed", detail="store_busy store=eneba")) for u, _ in urls]
    _CHECKOUT_SEMAPHORE.acquire()
    results: list[tuple[str, PurchaseResult]] = []
    want_qty = max(1, int(quantity or 1))
    seed_url = urls[0][0] if urls else ""
    try:
        with sync_playwright() as pw:
            browser = None
            page = None
            for proxy_idx, attempt_proxy in enumerate(_proxy_attempts()):
                if browser is not None and not _keep_browser_open():
                    browser.close()
                browser = _launch_chromium(pw, attempt_proxy)
                page = _checkout_page(browser)
                page = _resolve_eneba_page(page)
                if page is not None:
                    if proxy_idx:
                        log_event("eneba batch proxy retry; clearing cart before probes")
                    _eneba_probe_begin_clear(page, buyer, seed_url, want_qty)
                    break
            if page is None:
                return [(u, PurchaseResult("failed", detail="browser_not_started")) for u, _ in urls]
            for url, pa in urls:
                res = probe_eneba_cart_price(
                    page,
                    buyer,
                    url,
                    quantity=quantity,
                    purchasable_amount=pa,
                )
                results.append((url, res))
            if browser is not None and not _keep_browser_open():
                browser.close()
    finally:
        _CHECKOUT_SEMAPHORE.release()
        release_store_checkout(store_slot)
    return results
