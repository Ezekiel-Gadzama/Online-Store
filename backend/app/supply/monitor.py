"""Detect a stalled checkout page so the caller can close Chrome and restart."""
from __future__ import annotations

import hashlib
import time

from app.supply.logging_util import log_event


class PageWatchdog:
    """Samples a page's URL + text and reports when it stops changing.

    A checkout is "stalled" when neither the URL nor the visible body text has
    changed for ``stall_seconds`` — the page is just sitting there doing nothing.
    The caller should then close the browser and retry the attempt.
    """

    def __init__(self, page, *, stall_seconds: float = 60.0):
        self.page = page
        self.stall_seconds = stall_seconds
        self._last_sig: str | None = None
        self._last_change = time.monotonic()
        self._stalled = False

    def _signature(self) -> str:
        try:
            url = self.page.url or ""
            text = self.page.inner_text("body") or ""
        except Exception:
            return ""
        return hashlib.sha1((url + "\n" + text).encode("utf-8", "ignore")).hexdigest()

    def reset(self) -> None:
        self._last_sig = None
        self._last_change = time.monotonic()
        self._stalled = False

    def poll(self) -> bool:
        """Return True once the page has been unchanged for stall_seconds."""
        sig = self._signature()
        now = time.monotonic()
        if sig and sig != self._last_sig:
            self._last_sig = sig
            self._last_change = now
            self._stalled = False
            return False
        if not self._stalled and (now - self._last_change) >= self.stall_seconds:
            self._stalled = True
            log_event("watchdog: checkout stalled (page unchanged)")
            return True
        return False
