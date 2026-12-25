"""Block marketplace delivery without a confirmed purchase or with junk keys."""
from __future__ import annotations

import re

from app import models
from app.supply.templates_lib import family_for_product

_PLACEHOLDER_RES = (
    re.compile(r"eneba[-_ ]?gift", re.I),
    re.compile(r"review[-_ ]?default[-_ ]?key", re.I),
    re.compile(r"^placeholder\b", re.I),
    re.compile(r"\btest[-_ ]?key\b", re.I),
)

_MIN_ALNUM_LEN: dict[str, int] = {
    "xbox": 25,
    "playstation": 12,
    "steam": 15,
    "nintendo": 16,
    "epic": 16,
    "gift_card": 8,
    "subscription": 8,
    "software": 12,
}
_DEFAULT_MIN_ALNUM_LEN = 12


def _alnum_len(code: str) -> int:
    return len(re.sub(r"[^A-Za-z0-9]", "", code or ""))


def job_has_paid_purchase(job: models.SupplyFulfillmentJob) -> bool:
    for entry in job.attempt_log or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("event") == "purchase" and entry.get("status") == "paid":
            return True
    return False


def job_trusted_email_ingest(job: models.SupplyFulfillmentJob) -> bool:
    payload = job.parsed_payload if isinstance(job.parsed_payload, dict) else {}
    if payload.get("source") == "email_ingest":
        return True
    ref = payload.get("supplier_order_ref")
    return bool(ref and str(ref).strip())


def delivery_allowed(job: models.SupplyFulfillmentJob) -> str | None:
    if job_has_paid_purchase(job) or job_trusted_email_ingest(job):
        return None
    return "delivery blocked: no paid purchase in job log and no trusted supplier email key"


def code_delivery_reject_reason(code: str, product: models.Product) -> str | None:
    raw = (code or "").strip()
    if not raw:
        return "delivery blocked: empty activation code"
    for pattern in _PLACEHOLDER_RES:
        if pattern.search(raw):
            return f"delivery blocked: code looks like a placeholder ({raw[:24]})"
    family = family_for_product(product)
    need = _MIN_ALNUM_LEN.get(family, _DEFAULT_MIN_ALNUM_LEN)
    if _alnum_len(raw) < need:
        return (
            f"delivery blocked: code too short for {family} "
            f"(need {need} alphanumeric chars, got {_alnum_len(raw)})"
        )
    return None


def codes_delivery_reject_reason(codes: list[str], product: models.Product) -> str | None:
    for code in codes or []:
        reason = code_delivery_reject_reason(str(code), product)
        if reason:
            return reason
    return None