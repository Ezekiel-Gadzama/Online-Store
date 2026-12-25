"""Shared catalog files on disk (not duplicated per product)."""
from __future__ import annotations

import datetime
import json
from pathlib import Path

from paths import data_file, ensure_layout

ensure_layout()
FX_RATES_FILE = data_file("fx_rates.json")
PRICING_META_FILE = data_file("pricing_meta.json")
STATE_DIR = FX_RATES_FILE.parent


def persist_shared_fx(rates: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    FX_RATES_FILE.write_text(
        json.dumps(
            {
                "as_of": datetime.datetime.now(datetime.timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "source": "https://open.er-api.com/v6/latest/USD",
                "rates": rates,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def persist_pricing_meta(
    *,
    usd_to_ngn: float,
    ngn_per_rub: float,
    profit_mult: float,
    formula: str,
) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    PRICING_META_FILE.write_text(
        json.dumps(
            {
                "usd_to_ngn": usd_to_ngn,
                "ngn_per_rub_divisor": ngn_per_rub,
                "profit_multiplier": profit_mult,
                "formula": formula,
                "as_of": datetime.datetime.now(datetime.timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def load_shared_fx_rates() -> dict | None:
    if not FX_RATES_FILE.exists():
        return None
    try:
        data = json.loads(FX_RATES_FILE.read_text(encoding="utf-8"))
        rates = data.get("rates")
        return rates if isinstance(rates, dict) else None
    except Exception:
        return None