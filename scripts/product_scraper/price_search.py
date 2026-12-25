"""Query-only multi-site price search (no product.json write). See README."""
from __future__ import annotations
import json
from paths import CONFIG_DIR

def load_site_config():
    p = CONFIG_DIR / "sites.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"sources": []}

def search_cheapest(title: str, *, catalog_kind: str = "digital"):
    raise NotImplementedError("Use crossref.py for on-disk catalog pricing today.")
