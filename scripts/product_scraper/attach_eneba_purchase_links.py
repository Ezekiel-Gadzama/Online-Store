"""Attach high-confidence Eneba purchase URLs to catalog product.json rows (no Yandex).

Search: Eneba store HTML ``/us/store/all?text=…`` (listing links in SSR HTML).
Verify: fetch candidate PDP, ``unique_key`` match after ``enrich_product_dict``.

Gift cards: dedicated search query (brand + denomination + region); relaxed platform guard.
Wildberries stub rows: skipped with ``skipped_stub`` (``--skip-wb-stubs``, default on).

Optional LLM verify (local Ollama): ``--llm-verify`` or ``ENEBA_LINK_LLM_VERIFY=1``;
model ``ENEBA_LINK_LLM_MODEL`` (default ``qwen2.5:7b``), URL ``ENEBA_LINK_LLM_URL``.
Re-run only prior ``no_match`` keys: ``--llm-retry-no-match`` (without ``--reset-resume``).

Log: repo ``_tmp/eneba_link_attach.log``
Resume: ``state/data/eneba_link_attach_resume.json`` (or ``eneba_link_attach_resume_w{N}.json`` shards)

Example::

  # Default catalog: <repo>/products (paths.py). Optional override:
  # $env:ONLINE_STORE_PRODUCTS = '<repo>\\products'
  python attach_eneba_purchase_links.py --limit 20 --resume
  python attach_eneba_purchase_links.py --apply --all --resume
  $env:ENEBA_LINK_LLM_VERIFY = '1'
  python attach_eneba_purchase_links.py --llm-retry-no-match --resume --product-key '...'
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import time
import urllib.parse
from pathlib import Path

from catalog_fields import has_eneba_link, is_wildberries_stub_listing
from crossref import match_score, to_rub
from paths import DATA_DIR, ensure_layout, iter_product_json_files

PKG = Path(__file__).resolve().parent
REPO = PKG.parent.parent
LOG_PATH = REPO / "_tmp" / "eneba_link_attach.log"

import scraper  # noqa: E402
from catalog_enrich import enrich_product_dict  # noqa: E402
from region_extract import region_compatible  # noqa: E402

_SEARCH_URL = "https://www.eneba.com/us/store/all?text={query}"
_SLUG_HREF = re.compile(r'href="/us/([a-z0-9][a-z0-9\-]{8,})"', re.I)
_SKIP_SLUG_MARKERS = (
    "store/",
    "blog",
    "login",
    "cart",
    "checkout",
    "support",
    "privacy",
    "terms",
    "sell-on",
    "gift-card",
    "digital-gift-ideas",
)
_MYSTERY = re.compile(r"\b(random|mystery|try to get|raffle|surprise)\b", re.I)
_PRODUCT_SLUG_HINT = re.compile(
    r"(steam|xbox|playstation|ps[45]|nintendo|switch|uplay|ubisoft|gog|epic|ea-app|origin|gift|roblox|wallet)",
    re.I,
)
_GIFT_BLOB_MARKERS = (
    "giftcard",
    "gift-card",
    "gift card",
    "voucher",
    "wallet",
    "top-up",
    "topup",
    "xbox",
    "playstation",
    "psn",
    "roblox",
    "nintendo",
    "googleplay",
    "google play",
    "itunes",
    "steam wallet",
)
_DENOM_IN_KEY = re.compile(r"denom:([^|]+)", re.I)


def is_catalog_gift_card(doc: dict) -> bool:
    """Gift / wallet card rows (denom in unique_key + brand markers in name/key)."""
    if (doc.get("fulfillment") or "").strip().lower() == "gift_card":
        return True
    uk = (doc.get("unique_key") or "").lower()
    if not _DENOM_IN_KEY.search(uk):
        return False
    compact = re.sub(r"\s+", "", f"{uk} {doc.get('name') or ''} {doc.get('game') or ''}".lower())
    return any(re.sub(r"\s+", "", m) in compact for m in _GIFT_BLOB_MARKERS)


def _gift_brand_label(doc: dict) -> str:
    blob = f"{doc.get('unique_key') or ''} {doc.get('name') or ''} {doc.get('game') or ''}".lower()
    if "playstation" in blob or "psn" in blob:
        return "PlayStation PSN"
    if "xbox" in blob:
        return "Xbox"
    if "roblox" in blob:
        return "Roblox"
    if "nintendo" in blob or "eshop" in blob:
        return "Nintendo eShop"
    if "google play" in blob or "googleplay" in blob:
        return "Google Play"
    if "itunes" in blob or "app store" in blob or "appstore" in blob:
        return "iTunes App Store"
    if "steam" in blob and ("wallet" in blob or "gift" in blob):
        return "Steam Wallet"
    if "spotify" in blob:
        return "Spotify"
    if "netflix" in blob:
        return "Netflix"
    brand = (doc.get("brand") or doc.get("series") or "").strip()
    return brand or (doc.get("name") or "Gift Card")


def _denom_tokens(denom: str, name: str) -> list[str]:
    d = denom.lower().replace(" ", "")
    tokens = [d]
    m = re.match(r"(\d+)([a-z]{3})?", d)
    if not m:
        return tokens
    amt, cur = m.group(1), (m.group(2) or "").lower()
    if cur:
        tokens.extend([f"{amt}{cur}", f"{amt}-{cur}", f"{cur}{amt}"])
    sym = {"usd": "$", "gbp": "£", "eur": "€"}
    if cur in sym:
        tokens.append(f"{sym[cur]}{amt}")
        tokens.append(f"{amt} {cur.upper()}")
    if sym.get(cur) and f"{sym[cur]}{amt}" not in (name or ""):
        tokens.append(f"{amt}{sym[cur]}")
    return list(dict.fromkeys(tokens))


def _region_search_tokens(doc: dict) -> list[str]:
    reg = (
        doc.get("activation_country")
        or doc.get("region")
        or (doc.get("region_signals") or {}).get("activation_country")
        or "Global"
    )
    rs = str(reg).strip()
    low = rs.lower()
    if low in ("global", "worldwide", "region free", ""):
        return ["Global", "Worldwide"]
    if low == "united states":
        return ["United States", "USA", "US"]
    if low == "united kingdom":
        return ["United Kingdom", "UK"]
    if low == "europe":
        return ["Europe", "EU"]
    return [rs]


def _gift_denom_query(doc: dict) -> str:
    """Single ASCII denomination phrase for Eneba search (no £/€ in URL)."""
    name = doc.get("name") or ""
    sym = re.search(r"([\$£€])\s*(\d+(?:\.\d+)?)", name)
    if sym:
        sign, amt = sym.group(1), sym.group(2)
        cur = {"$": "USD", "£": "GBP", "€": "EUR"}.get(sign, "USD")
        return f"{amt} {cur}"
    uk = doc.get("unique_key") or ""
    dm = _DENOM_IN_KEY.search(uk)
    denom = (dm.group(1) if dm else "").lower().replace(" ", "")
    m = re.match(r"(\d+(?:\.\d+)?)([a-z]{3})?", denom)
    if not m:
        return denom
    amt, cur = m.group(1), (m.group(2) or "").lower()
    if cur:
        return f"{amt} {cur.upper()}"
    return amt


def eneba_gift_card_search_query(doc: dict) -> str:
    """Explicit brand + denomination + region (ASCII — safe for Eneba ``text=`` query)."""
    brand = _gift_brand_label(doc)
    denom_q = _gift_denom_query(doc)
    reg_parts = _region_search_tokens(doc)
    region = reg_parts[0] if reg_parts else "Global"
    q = f"{denom_q} {brand} Gift Card {region}".strip()
    return re.sub(r"\s+", " ", q)[:140]


def eneba_search_query(doc: dict) -> str:
    """Title + activation region/edition only (no platform — many rows have bad platform fields)."""
    from media_enrich_search import clean_search_title
    from region_extract import crossref_region_token

    q = clean_search_title(doc)
    if not q or q == "game":
        q = (doc.get("game") or doc.get("name") or "").strip()
    blob = f"{doc.get('name') or ''} {doc.get('game') or ''}".lower()
    if "steam" in blob and "steam" not in q.lower():
        q = f"{q} steam"
    tok = crossref_region_token(doc)
    if tok and tok.lower() not in q.lower():
        q = f"{q} {tok}".strip()
    ed = (doc.get("edition") or "").strip()
    if ed and ed.lower() not in ("standard", ""):
        if ed.lower() not in q.lower():
            q = f"{q} {ed}".strip()
    uk = doc.get("unique_key") or ""
    dm = re.search(r"denom:([^|]+)", uk)
    if dm and dm.group(1).lower() not in q.lower():
        q = f"{q} {dm.group(1)}".strip()
    reg = (
        doc.get("activation_country")
        or doc.get("region")
        or (doc.get("region_signals") or {}).get("activation_country")
        or "Global"
    )
    if str(reg).strip().lower() in ("global", "worldwide") and "global" not in q.lower():
        q = f"{q} key global".strip()
    return q[:140]

_sleep_s = float(os.environ.get("ENEBA_LINK_SLEEP", os.environ.get("ENEBA_LINK_ATTACH_SLEEP", "2.0")))
_last_http_at = 0.0


def _throttle() -> None:
    global _last_http_at
    gap = _sleep_s - (time.time() - _last_http_at)
    if gap > 0:
        time.sleep(gap)
    _last_http_at = time.time()


def _log(msg: str) -> None:
    line = f"{datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} {msg}"
    print(line, flush=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _resume_path(worker_id: int | None) -> Path:
    if worker_id is None:
        return DATA_DIR / "eneba_link_attach_resume.json"
    return DATA_DIR / f"eneba_link_attach_resume_w{worker_id}.json"


def _load_resume(path: Path) -> dict:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "done_keys": [],
        "no_match_keys": [],
        "attached": 0,
        "skipped_have": 0,
        "skipped_stub": 0,
        "no_match": 0,
        "llm_match": 0,
        "errors": 0,
    }


def _save_resume(path: Path, state: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _search_slugs(query: str, *, limit: int = 24) -> list[str]:
    _throttle()
    url = _SEARCH_URL.format(query=urllib.parse.quote(query))
    html = scraper.fetch_page(url, timeout=90, tries=2)
    seen: list[str] = []
    for slug in _SLUG_HREF.findall(html or ""):
        low = slug.lower()
        if any(m in low for m in _SKIP_SLUG_MARKERS):
            continue
        if not _PRODUCT_SLUG_HINT.search(low) and slug.count("-") < 4:
            continue
        if slug in seen:
            continue
        seen.append(slug)
        if len(seen) >= limit:
            break
    return seen


def _slug_title_guess(slug: str) -> str:
    return re.sub(r"\s+", " ", slug.replace("-", " ")).strip()


def _edition_guard(doc: dict, hit_name: str) -> bool:
    from catalog_identity import edition_from_doc

    ed = (edition_from_doc(doc) or "Standard").strip().lower()
    if ed in ("standard", ""):
        return True
    return ed.replace(" ", "") in hit_name.lower().replace(" ", "").replace("-", "")


def _gift_platform_guard(doc: dict, hit_name: str, slug: str) -> bool:
    """Gift cards: require brand in listing, ignore wrong catalog platform field."""
    blob = f"{slug} {hit_name}".lower()
    src = f"{doc.get('unique_key') or ''} {doc.get('name') or ''}".lower()
    if "xbox" in src:
        return "xbox" in blob
    if "playstation" in src or "psn" in src:
        return "playstation" in blob or "psn" in blob
    if "roblox" in src:
        return "roblox" in blob
    if "nintendo" in src or "eshop" in src:
        return "nintendo" in blob or "eshop" in blob
    if "google play" in src or "googleplay" in src.replace(" ", ""):
        return "google play" in blob or "google-play" in blob
    if "steam" in src and ("wallet" in src or "gift" in src):
        return "steam" in blob and ("wallet" in blob or "gift" in blob)
    return True


def _platform_guard(doc: dict, hit_name: str, slug: str) -> bool:
    if is_catalog_gift_card(doc):
        return _gift_platform_guard(doc, hit_name, slug)
    plats = doc.get("platforms") if isinstance(doc.get("platforms"), list) else None
    if plats and len(plats) > 1:
        return True
    plat = (doc.get("platform") or "PC").strip().lower()
    name_blob = f"{doc.get('name') or ''} {doc.get('game') or ''}".lower()
    if "steam" in name_blob and "steam" in slug.lower():
        return True
    if "xbox" in name_blob and "xbox" in slug.lower():
        return True
    if ("playstation" in name_blob or "ps4" in name_blob or "ps5" in name_blob) and (
        "playstation" in slug.lower() or "-ps4" in slug.lower() or "-ps5" in slug.lower()
    ):
        return True
    blob = f"{slug} {hit_name}".lower()
    hints = {
        "pc": ("steam", "pc ", "gog", "epic", "uplay", "ubisoft", "battlenet", "origin"),
        "xbox series": ("xbox-series", "xbox series", "xbox-live"),
        "xbox one": ("xbox-one", "xbox live"),
        "ps5": ("ps5", "playstation-5", "playstation 5"),
        "ps4": ("ps4", "playstation-4", "playstation 4"),
        "switch": ("switch", "nintendo"),
    }
    for key, tokens in hints.items():
        if plat.startswith(key) or plat == key:
            return any(t in blob for t in tokens)
    return True


def _denom_guard(doc: dict, hit_name: str, slug: str = "") -> bool:
    uk = doc.get("unique_key") or ""
    m = _DENOM_IN_KEY.search(uk)
    if not m:
        return True
    denom = m.group(1)
    blob = re.sub(r"[\s\-_]", "", f"{slug} {hit_name}".lower())
    for tok in _denom_tokens(denom, hit_name):
        t = re.sub(r"[\s\-_]", "", tok.lower())
        if t and t in blob:
            return True
    if denom.lower().replace(" ", "") in hit_name.lower().replace(" ", ""):
        return True
    return denom.replace("eur", "€").lower() in hit_name.lower()


def _region_slug_guard(doc: dict, slug: str, hit_name: str) -> bool:
    want = (
        doc.get("activation_country")
        or doc.get("region")
        or (doc.get("region_signals") or {}).get("activation_country")
        or "Global"
    )
    want_s = str(want).strip().lower()
    blob = f"{slug} {hit_name}".lower()
    if want_s in ("global", "worldwide", "region free", ""):
        return "global" in blob or "worldwide" in blob or "region" not in slug
    alias = {
        "united states": ("united-states", "united states", "north-america", "usa"),
        "europe": ("europe", "eu", "european"),
        "united kingdom": ("united-kingdom", " uk "),
        "turkey": ("turkey", "turkiye"),
    }
    for key, tokens in alias.items():
        if want_s == key or want_s in key:
            return any(t in blob for t in tokens)
    token = want_s.replace(" ", "-")
    return token in blob or want_s in blob


def _soft_game_match(doc: dict, p: dict) -> bool:
    from catalog_identity import _slug_axis

    dg = _slug_axis(doc.get("game") or doc.get("name") or "")
    pg = _slug_axis(p.get("game") or p.get("name") or "")
    if not dg or not pg:
        return False
    if dg == pg or dg.startswith(pg) or pg.startswith(dg):
        return True
    return match_score(p.get("game") or "", doc.get("game") or doc.get("name") or "") >= 0.65


def _high_confidence_gift(doc: dict, p: dict, slug: str, *, min_title_score: float) -> bool:
    name = p.get("name") or ""
    doc_key = (doc.get("unique_key") or "").strip()
    cand_key = _candidate_unique_key(p)
    if doc_key and cand_key == doc_key:
        return True
    ref = doc.get("name") or ""
    title_sc = match_score(name, ref)
    min_eff = min(min_title_score, 0.58)
    if title_sc < min_eff:
        return False
    if not _region_slug_guard(doc, slug, name):
        return False
    if not _denom_guard(doc, name, slug):
        return False
    if not _gift_platform_guard(doc, name, slug):
        return False
    if not _shared_guard(doc, name):
        return False
    return True


def _high_confidence(doc: dict, p: dict, slug: str, *, min_title_score: float) -> bool:
    if is_catalog_gift_card(doc):
        return _high_confidence_gift(doc, p, slug, min_title_score=min_title_score)
    doc_key = (doc.get("unique_key") or "").strip()
    cand_key = _candidate_unique_key(p)
    name = p.get("name") or ""
    if doc_key and cand_key == doc_key:
        return True
    ref = doc.get("name") or doc.get("game") or ""
    title_sc = max(match_score(name, ref), match_score(name, doc.get("game") or ""))
    min_eff = min_title_score
    if "|sku:" in doc_key:
        min_eff = min(min_title_score, 0.66)
    if title_sc < min_eff:
        return False
    if not _soft_game_match(doc, p):
        return False
    if not _region_slug_guard(doc, slug, name):
        return False
    if "|sku:" in doc_key and title_sc >= min_eff:
        return True
    return False


def _shared_guard(doc: dict, hit_name: str) -> bool:
    uk = doc.get("unique_key") or ""
    if "|shared" not in uk.lower():
        return True
    return bool(re.search(r"\bshared\b|\baccount\b", hit_name, re.I))


def _candidate_unique_key(p: dict) -> str:
    tmp = {
        "name": p.get("name"),
        "game": p.get("game"),
        "edition": p.get("edition"),
        "platform": p.get("platform"),
        "platforms": p.get("platforms"),
        "account_type": p.get("account_type"),
        "region": p.get("region"),
        "listing_body": (p.get("description") or "")[:8000],
        "source_store": "Eneba",
    }
    enrich_product_dict(tmp)
    if tmp.get("unique_key"):
        return str(tmp["unique_key"])
    return scraper.unique_key(p, platforms=p.get("platforms"))


def _fetch_parsed(slug: str) -> dict | None:
    _throttle()
    html = scraper.fetch_page(f"https://www.eneba.com/us/{slug}", timeout=90, tries=2)
    apollo = scraper.extract_apollo(html)
    if not apollo:
        return None
    p = scraper.parse_product(apollo)
    if not p:
        return None
    if p.get("cheapest_usd") is None:
        return None
    blob = (p.get("name") or "") + " " + (p.get("description") or "")
    if "vpn" in blob.lower():
        return None
    if _MYSTERY.search(p.get("name") or ""):
        return None
    p["slug"] = slug
    return p


def _gift_search_queries(doc: dict) -> list[str]:
    """Ordered Eneba ``text=`` queries (primary + short alternates)."""
    seen: list[str] = []

    def _add(q: str) -> None:
        q = re.sub(r"\s+", " ", q.strip())
        if q and q not in seen:
            seen.append(q)

    _add(eneba_gift_card_search_query(doc))
    brand = _gift_brand_label(doc)
    denom = _gift_denom_query(doc)
    for reg in _region_search_tokens(doc)[:3]:
        _add(f"{denom} {brand} Gift Card {reg}")
        _add(f"{brand} Gift Card {denom} {reg}")
        _add(f"{brand} {denom} {reg}")
    return seen[:6]


def _search_slugs_for_doc(doc: dict, *, limit: int = 24) -> list[str]:
    if not is_catalog_gift_card(doc):
        q = eneba_search_query(doc)
        return _search_slugs(q, limit=limit) if q else []
    merged: list[str] = []
    for q in _gift_search_queries(doc):
        for slug in _search_slugs(q, limit=limit):
            if slug not in merged:
                merged.append(slug)
            if len(merged) >= limit:
                return merged
    return merged


def _gift_slug_plausible(doc: dict, slug: str) -> bool:
    s = re.sub(r"[\s\-_]", "", slug.lower())
    blob = f"{slug} {_slug_title_guess(slug)}".lower()
    if not any(m in blob for m in ("gift", "wallet", "live", "psn", "voucher")):
        return False
    uk = doc.get("unique_key") or ""
    dm = _DENOM_IN_KEY.search(uk)
    if not dm:
        return True
    for tok in _denom_tokens(dm.group(1), doc.get("name") or ""):
        t = re.sub(r"[\s\-_]", "", tok.lower())
        if t and t in s:
            return True
    return False


def _pick_eneba_listing(
    doc: dict,
    *,
    min_title_score: float,
    llm_verify: bool = False,
) -> tuple[str, dict, str] | None:
    """Return ``(slug, parsed, via)`` where ``via`` is ``det`` | ``llm``."""
    from eneba_link_llm_verify import llm_pick_match

    gift = is_catalog_gift_card(doc)
    query = eneba_gift_card_search_query(doc) if gift else eneba_search_query(doc)
    if not query and not gift:
        return None
    slugs = _search_slugs_for_doc(doc)
    if not slugs:
        return None
    if not query:
        query = _gift_search_queries(doc)[0]

    scored: list[tuple[float, str]] = []
    for slug in slugs:
        title_guess = _slug_title_guess(slug)
        sc = match_score(title_guess, query)
        scored.append((sc, slug))
    scored.sort(key=lambda t: (-t[0], t[1]))
    want_global = str(doc.get("activation_country") or doc.get("region") or "Global").lower() in (
        "global",
        "worldwide",
    )
    if want_global:
        scored.sort(
            key=lambda t: (
                -t[0],
                0 if "global" in t[1] else 1,
                t[1],
            )
        )

    llm_candidates: list[dict] = []
    borderline_only = False
    min_search_sc = 0.45

    for _sc, slug in scored[:8]:
        plausible_gift = gift and _gift_slug_plausible(doc, slug)
        if _sc < min_search_sc and not plausible_gift:
            continue
        borderline = min_search_sc <= _sc < min_title_score
        try:
            p = _fetch_parsed(slug)
        except Exception:
            continue
        if not p:
            continue
        name = p.get("name") or ""
        if not region_compatible(doc, name, p.get("description")):
            continue
        if not is_catalog_gift_card(doc) and not _edition_guard(doc, name):
            continue
        if not _platform_guard(doc, name, slug):
            continue
        if not _denom_guard(doc, name, slug):
            continue
        if not _shared_guard(doc, name):
            continue
        conf = _high_confidence(doc, p, slug, min_title_score=min_title_score)
        if conf:
            return slug, p, "det"
        llm_candidates.append(
            {
                "slug": slug,
                "name": name,
                "price": p.get("cheapest_usd"),
                "_parsed": p,
                "search_score": _sc,
            }
        )
        if borderline:
            borderline_only = True

    if not llm_verify or not llm_candidates:
        return None

    use_llm = borderline_only or len(llm_candidates) > 0
    if not use_llm:
        return None

    slim = [{k: c[k] for k in ("slug", "name", "price") if k in c} for c in llm_candidates[:5]]
    ok, pick_slug = llm_pick_match(doc, slim)
    if not ok or not pick_slug:
        return None
    for c in llm_candidates:
        if c.get("slug") == pick_slug and c.get("_parsed"):
            return pick_slug, c["_parsed"], "llm"
    return None


def _merge_eneba_link(doc: dict, slug: str, p: dict) -> bool:
    url = f"https://www.eneba.com/us/{slug}"
    links = list(doc.get("purchase_links") or [])
    for link in links:
        if isinstance(link, dict) and (link.get("url") or "").startswith("https://www.eneba.com"):
            return False
    usd = p.get("cheapest_usd")
    link = {
        "store": "eneba",
        "name": p.get("name"),
        "url": url,
    }
    if usd is not None:
        link["price_native"] = round(float(usd), 2)
        link["currency"] = "USD"
        rub = to_rub(usd, "USD")
        if rub is not None:
            link["price_rub"] = rub
    links.append(link)
    doc["purchase_links"] = links
    if not doc.get("eneba_url"):
        doc["eneba_url"] = url
    if not doc.get("eneba_slug"):
        doc["eneba_slug"] = slug
    doc["eneba_link_attached_at"] = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    return True


def _shard_ok(unique_key: str, worker_id: int | None, worker_count: int) -> bool:
    if worker_id is None or worker_count <= 1:
        return True
    bucket = int(hashlib.sha256(unique_key.encode("utf-8")).hexdigest(), 16) % worker_count
    return bucket == worker_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Attach Eneba purchase links to catalog products")
    parser.add_argument("--apply", action="store_true", help="Write product.json (default: dry-run)")
    parser.add_argument("--resume", action="store_true", help="Skip unique_keys already in resume file")
    parser.add_argument("--reset-resume", action="store_true", help="Clear resume before run")
    parser.add_argument("--limit", type=int, default=None, help="Process at most N missing-link products")
    parser.add_argument("--all", action="store_true", help="Process entire catalog (no limit)")
    parser.add_argument("--worker-id", type=int, default=None, help="Shard id 0..workers-1")
    parser.add_argument("--workers", type=int, default=1, help="Parallel shard count")
    parser.add_argument(
        "--min-score",
        type=float,
        default=float(os.environ.get("ENEBA_LINK_MIN_SCORE", "0.82")),
        help="Min title match score when unique_key differs (default 0.82)",
    )
    parser.add_argument("--product-key", default=None, help="Only this catalog unique_key")
    parser.add_argument(
        "--keys-file",
        type=Path,
        default=None,
        help="Only unique_keys listed in file (one per line); does not reset resume",
    )
    parser.add_argument(
        "--skip-wb-stubs",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Skip Wildberries placeholder catalog rows (default: skip)",
    )
    llm_env = os.environ.get("ENEBA_LINK_LLM_VERIFY", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    parser.add_argument(
        "--llm-verify",
        action="store_true",
        default=llm_env,
        help="Use local Ollama for borderline / failed deterministic matches",
    )
    parser.add_argument(
        "--llm-retry-no-match",
        action="store_true",
        help="Only reprocess unique_keys listed in resume no_match_keys (not with --reset-resume)",
    )
    args = parser.parse_args()

    only_keys: set[str] | None = None
    if args.keys_file is not None:
        p = args.keys_file if args.keys_file.is_absolute() else (PKG / args.keys_file)
        if not p.is_file():
            raise SystemExit(f"--keys-file not found: {p}")
        only_keys = {
            ln.strip()
            for ln in p.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        }

    worker_id = args.worker_id
    if worker_id is None and os.environ.get("ENEBA_LINK_WORKER_ID", "").strip().isdigit():
        worker_id = int(os.environ["ENEBA_LINK_WORKER_ID"])
    workers = max(1, int(args.workers or 1))
    if workers > 1 and worker_id is None:
        worker_id = 0

    ensure_layout()
    resume_path = _resume_path(worker_id if workers > 1 else None)
    if args.reset_resume and resume_path.is_file():
        resume_path.unlink()
    state = _load_resume(resume_path)
    done = set(state.get("done_keys") or [])
    no_match_keys = set(state.get("no_match_keys") or [])
    retry_no_match = bool(args.llm_retry_no_match and not args.reset_resume)

    limit = None if args.all else args.limit
    processed = 0
    dry = not args.apply

    _log(
        f"start dry_run={dry} resume={args.resume} shard={worker_id}/{workers} "
        f"limit={limit} min_score={args.min_score} skip_wb_stubs={args.skip_wb_stubs} "
        f"llm_verify={args.llm_verify} llm_retry_no_match={retry_no_match} "
        f"keys_file={len(only_keys) if only_keys is not None else 'all'}"
    )

    for pf in sorted(iter_product_json_files()):
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            state["errors"] = int(state.get("errors", 0)) + 1
            continue
        key = doc.get("unique_key") or str(pf)
        if args.product_key and key != args.product_key:
            continue
        if only_keys is not None and key not in only_keys:
            continue
        if not _shard_ok(key, worker_id if workers > 1 else None, workers):
            continue
        if retry_no_match:
            if key not in no_match_keys:
                continue
        elif args.resume and key in done:
            continue
        if args.skip_wb_stubs and is_wildberries_stub_listing(doc):
            state["skipped_stub"] = int(state.get("skipped_stub", 0)) + 1
            _log(f"skipped_stub {key}")
            if args.resume:
                done.add(key)
            continue
        if has_eneba_link(doc):
            state["skipped_have"] = int(state.get("skipped_have", 0)) + 1
            if args.resume:
                done.add(key)
            continue
        if limit is not None and processed >= limit:
            break

        processed += 1
        try:
            picked = _pick_eneba_listing(
                doc,
                min_title_score=args.min_score,
                llm_verify=bool(args.llm_verify),
            )
        except Exception as e:
            state["errors"] = int(state.get("errors", 0)) + 1
            _log(f"ERR key={key[:60]} {repr(e)[:120]}")
            done.add(key)
            continue

        if not picked:
            state["no_match"] = int(state.get("no_match", 0)) + 1
            no_match_keys.add(key)
            state["no_match_keys"] = sorted(no_match_keys)
            _log(f"no_match {key}")
            done.add(key)
            _save_resume(
                resume_path,
                {**state, "done_keys": sorted(done), "no_match_keys": sorted(no_match_keys)},
            )
            continue

        slug, p, via = picked
        url = f"https://www.eneba.com/us/{slug}"
        if via == "llm":
            state["llm_match"] = int(state.get("llm_match", 0)) + 1
            _log(f"match_llm {key} -> {slug}")
        else:
            _log(f"match {key} -> {slug}")
        no_match_keys.discard(key)
        state["no_match_keys"] = sorted(no_match_keys)

        if dry:
            done.add(key)
            continue

        if _merge_eneba_link(doc, slug, p):
            pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            state["attached"] = int(state.get("attached", 0)) + 1
        done.add(key)
        state["done_keys"] = sorted(done)
        _save_resume(resume_path, state)

    state["done_keys"] = sorted(done)
    _save_resume(resume_path, state)
    _log(
        f"done processed={processed} attached={state.get('attached', 0)} "
        f"no_match={state.get('no_match', 0)} skipped_stub={state.get('skipped_stub', 0)} "
        f"llm_match={state.get('llm_match', 0)} errors={state.get('errors', 0)}"
    )


if __name__ == "__main__":
    main()