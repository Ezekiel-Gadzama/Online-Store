"""Nigeria list prices for major brands (extend state/brand_ngn_prices.json)."""
import json
import re
from pathlib import Path

from paths import data_file, ensure_layout

ensure_layout()
CACHE_FILE = data_file("brand_ngn_prices.json")

# Seed rows: normalized title fragment -> NGN (public list / official pages where known)
_DEFAULT = {
    "google one 100 gb": {"ngn": 1900, "source": "https://one.google.com/about/plans"},
    "google one 200 gb": {"ngn": 2900, "source": "https://one.google.com/about/plans"},
    "google one 2 tb": {"ngn": 11500, "source": "https://one.google.com/about/plans"},
    "youtube premium individual": {"ngn": 1300, "source": "https://www.youtube.com/premium"},
    "netflix mobile ng": {"ngn": 1200, "source": "https://www.netflix.com/ng/plans"},
    "netflix basic": {"ngn": 3000, "source": "https://www.netflix.com/ng/plans"},
    "spotify individual": {"ngn": 900, "source": "https://www.spotify.com/ng/premium"},
    "microsoft 365 personal": {"ngn": 3200, "source": "https://www.microsoft.com/en-ng/microsoft-365"},
    "canva pro": {"ngn": 4500, "source": "https://www.canva.com/pricing"},
}


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _load_table():
    table = dict(_DEFAULT)
    if CACHE_FILE.exists():
        try:
            extra = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            for k, v in (extra or {}).items():
                table[_norm(k)] = v
        except Exception:
            pass
    return table


def lookup_official_ngn(name):
    """Best-effort match on product title; returns {ngn, source} or None."""
    blob = _norm(name)
    if not blob:
        return None
    table = _load_table()
    best = None
    best_len = 0
    for key, row in table.items():
        if key in blob and len(key) > best_len:
            best = row
            best_len = len(key)
    return best