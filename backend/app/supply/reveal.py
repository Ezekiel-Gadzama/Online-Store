"""Reveal a key a supplier sends as an email LINK instead of inline text.

Some shops (Eneba) email a redeem link; the key only appears after opening the
link, clearing the cookie/human-check wall, and clicking a reveal button. Others
may put the key straight in the mail or expose an order page. One class per shop
shares the browsing / verification / reveal plumbing in ``KeyRevealer`` so the
per-store subclasses stay tiny.
"""
from __future__ import annotations

import re
import time

from app.config import settings
from app.supply.logging_util import log_event


class KeyRevealer:
    store_id: str = "generic"
    cookie_labels: tuple[str, ...] = (
        "Accept all",
        "Accept cookies",
        "Accept",
        "I agree",
        "Got it",
    )
    human_check_markers: tuple[str, ...] = (
        "are you a real human",
        "verify you are human",
        "safety first",
        "just a moment",
        "checking your browser",
        "verify your identity",
    )
    reveal_button_re = re.compile(
        r"reveal|show (?:the\s+)?key|view key|get key|show code|view code|"
        r"display key|reveal key|show product",
        re.I,
    )

    # ---- public API ----
    def reveal(self, url: str) -> list[str]:
        return []

    # ---- shared plumbing ----
    def _launch(self, pw):
        from app.supply.buyers.playwright_flow import _launch_chromium

        # Redeem pages are geo-blocked on the direct connection; the local proxy
        # gives a non-blocked exit. Direct first only for stores that need it.
        proxy = (settings.CHROME_PROXY or "").strip() or None
        return _launch_chromium(pw, proxy)

    def _accept_cookies(self, page) -> None:
        for label in self.cookie_labels:
            try:
                btn = page.get_by_role("button", name=re.compile(rf"^{re.escape(label)}$", re.I))
                if btn.count() and btn.first.is_visible():
                    btn.first.click(timeout=2500)
                    page.wait_for_timeout(500)
                    return
            except Exception:
                continue

    def _wait_past_human_check(self, page, timeout_s: int = 30) -> bool:
        """Wait for a bot wall to clear (Turnstile often auto-passes). Type nothing."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            body = (page.inner_text("body") or "").lower()
            if not any(marker in body for marker in self.human_check_markers):
                return True
            try:
                if page.locator("iframe[src*='turnstile'], iframe[src*='hcaptcha']").count():
                    page.wait_for_timeout(1500)
                    continue
            except Exception:
                pass
            page.wait_for_timeout(1200)
        return False

    def _click_reveal(self, page, timeout_s: int = 20) -> bool:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            for loc in (
                page.get_by_role("button", name=self.reveal_button_re),
                page.get_by_role("link", name=self.reveal_button_re),
                page.locator("button, a, [role='button']").filter(
                    has_text=self.reveal_button_re
                ),
            ):
                try:
                    if loc.count() and loc.first.is_visible():
                        loc.first.click(timeout=3000)
                        log_event(f"reveal clicked store={self.store_id}")
                        page.wait_for_timeout(1500)
                        return True
                except Exception:
                    continue
            page.wait_for_timeout(800)
        return False

    @staticmethod
    def _extract_codes(text: str) -> list[str]:
        from app.supply.email_ingest import extract_codes

        return extract_codes(text or "")


class EnebaRevealer(KeyRevealer):
    store_id = "eneba"

    def reveal(self, url: str) -> list[str]:
        from playwright.sync_api import sync_playwright

        target = (url or "").strip()
        if not target:
            return []
        log_event("reveal start store=eneba")
        with sync_playwright() as pw:
            browser = None
            try:
                browser = self._launch(pw)
                page = browser.new_page()
                page.goto(target, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(2500)
                self._accept_cookies(page)
                if not self._wait_past_human_check(page, timeout_s=30):
                    log_event("reveal blocked by human check")
                    return []
                # The key is behind a reveal button; press it (possibly per item).
                for _ in range(3):
                    if not self._click_reveal(page):
                        break
                    page.wait_for_timeout(1200)
                codes = self._extract_codes(page.inner_text("body") or "")
                if codes:
                    log_event(f"reveal read {len(codes)} code(s)")
                else:
                    log_event("reveal found no code")
                return codes
            except Exception as exc:
                log_event(f"reveal error {type(exc).__name__}")
                return []
            finally:
                if browser is not None:
                    try:
                        browser.close()
                    except Exception:
                        pass


_REVEALERS: dict[str, KeyRevealer] = {"eneba": EnebaRevealer()}


def revealer_for(store_id: str | None) -> KeyRevealer:
    return _REVEALERS.get((store_id or "").lower(), KeyRevealer())
