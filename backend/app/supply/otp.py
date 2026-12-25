"""One-time-password source for checkout steps that need a bank/OPay code.

Wire an SMS forwarder here later: it drops the latest code into an env var or a
file and the checkout fills it automatically. Until one is configured,
``current_code()`` returns "" and the buyer falls back to the manual 3-D-Secure
/ OTP pause, so behaviour is unchanged.
"""
from __future__ import annotations

import os
from pathlib import Path


class OtpProvider:
    store_id: str = "generic"

    def current_code(self) -> str:
        return ""


class EnvOtpProvider(OtpProvider):
    """Read a code a helper (SMS forwarder, macro) has just written."""

    def current_code(self) -> str:
        code = (os.environ.get("SUPPLY_OTP_CODE") or "").strip()
        if code:
            return code
        path = (os.environ.get("SUPPLY_OTP_FILE") or "").strip()
        if path:
            try:
                return Path(path).read_text(encoding="utf-8").strip()
            except Exception:
                return ""
        return ""


_PROVIDER: OtpProvider = EnvOtpProvider()


def get_otp_provider() -> OtpProvider:
    return _PROVIDER
