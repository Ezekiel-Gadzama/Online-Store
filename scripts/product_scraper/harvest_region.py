"""Storefront country/region from harvest URL paths (before page text signals)."""
from __future__ import annotations

import os
import re
from urllib.parse import urlparse

_ISO2_TO_COUNTRY: dict[str, str] = {
    "gb": "United Kingdom",
    "uk": "United Kingdom",
    "us": "United States",
    "de": "Germany",
    "fr": "France",
    "br": "Brazil",
    "nl": "Netherlands",
    "es": "Spain",
    "it": "Italy",
    "au": "Australia",
    "ca": "Canada",
    "mx": "Mexico",
    "pl": "Poland",
    "tr": "Turkey",
    "ru": "Russia",
    "ae": "United Arab Emirates",
    "sa": "Saudi Arabia",
    "in": "India",
    "jp": "Japan",
    "kr": "South Korea",
    "sg": "Singapore",
    "hk": "Hong Kong",
    "tw": "Taiwan",
    "id": "Indonesia",
    "my": "Malaysia",
    "ph": "Philippines",
    "th": "Thailand",
    "vn": "Vietnam",
    "za": "South Africa",
    "ng": "Nigeria",
    "eg": "Egypt",
    "ar": "Argentina",
    "cl": "Chile",
    "co": "Colombia",
    "pt": "Portugal",
    "at": "Austria",
    "ch": "Switzerland",
    "se": "Sweden",
    "no": "Norway",
    "dk": "Denmark",
    "fi": "Finland",
    "ie": "Ireland",
    "be": "Belgium",
    "nz": "New Zealand",
}

# Startselect / SEAGM style locale tokens in the first path segment
_LOCALE_SEGMENT = re.compile(r"^([a-z]{2})-([a-z]{2})$", re.I)

_LABEL_TO_SITE: dict[str, str] = {
    "startselect": "startselect",
    "cjs cd keys": "cdkeys",
    "cdkeys": "cdkeys",
    "instant gaming": "instant_gaming",
    "mmoga": "mmoga",
    "seagm": "seagm",
    "offgamers": "offgamers",
    "hrk game": "hrk",
    "hrk": "hrk",
    "difmark": "difmark",
    "play-asia": "playasia",
    "playasia": "playasia",
    "recharge.com": "recharge",
    "recharge": "recharge",
    "nuuvem": "nuuvem",
    "eneba": "eneba",
}


def site_id_from_store(store_label: str | None) -> str | None:
    if not store_label:
        return None
    key = store_label.strip().lower()
    if key in _LABEL_TO_SITE:
        return _LABEL_TO_SITE[key]
    compact = key.replace(" ", "").replace("-", "")
    for label, sid in _LABEL_TO_SITE.items():
        if label.replace(" ", "").replace("-", "") == compact:
            return sid
    return None


def _country_from_iso2(code: str) -> str | None:
    return _ISO2_TO_COUNTRY.get((code or "").lower())


def _from_locale_segment(seg: str) -> str | None:
    m = _LOCALE_SEGMENT.match(seg or "")
    if not m:
        return None
    lang, country = m.group(1).lower(), m.group(2).lower()
    # en-gb, gb-en, br-en — storefront country when segment maps to ISO2
    if country in _ISO2_TO_COUNTRY:
        return _country_from_iso2(country)
    if lang in _ISO2_TO_COUNTRY and lang not in ("en",):
        return _country_from_iso2(lang)
    return None


def derive_harvest_region(
    *,
    url: str,
    site_id: str | None = None,
    store_label: str | None = None,
) -> str | None:
    """Return activation country for this listing URL, or None if unknown."""
    if not url or not url.startswith("http"):
        return _env_store_country()

    sid = (site_id or site_id_from_store(store_label) or "").lower()
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    parts = [p for p in parsed.path.split("/") if p]

    if not sid and "startselect" in host:
        sid = "startselect"
    if not sid and "offgamers" in host:
        sid = "offgamers"
    if not sid and "recharge.com" in host:
        sid = "recharge"
    if not sid and "seagm.com" in host:
        sid = "seagm"
    if not sid and "nuuvem.com" in host:
        sid = "nuuvem"

    if sid == "startselect" or "startselect.com" in host:
        if parts:
            c = _from_locale_segment(parts[0])
            if c:
                return c
        if parts and parts[0].lower() in _ISO2_TO_COUNTRY:
            return _country_from_iso2(parts[0])

    if sid == "offgamers" or "offgamers.com" in host:
        if parts and parts[0].lower() in _ISO2_TO_COUNTRY:
            return _country_from_iso2(parts[0])

    if sid == "recharge" or "recharge.com" in host:
        # https://www.recharge.com/en/gb/gaming/...
        if len(parts) >= 2 and parts[0].lower() in ("en", "de", "fr", "es", "it", "nl", "pl"):
            cc = parts[1].lower()
            if cc in _ISO2_TO_COUNTRY:
                return _country_from_iso2(cc)

    if sid == "seagm" or "seagm.com" in host:
        for seg in parts[:3]:
            c = _from_locale_segment(seg)
            if c:
                return c

    if sid == "nuuvem" or "nuuvem.com" in host:
        if parts:
            c = _from_locale_segment(parts[0])
            if c:
                return c

    if sid == "playasia" or "play-asia.com" in host:
        # Locale path is usually language; country-specific SKUs still in title.
        pass

    env = _env_store_country()
    if env and sid in ("hrk", "difmark", "mmoga", "cdkeys", "instant_gaming"):
        return env
    return None


def _env_store_country() -> str | None:
    raw = os.environ.get("HARVEST_STORE_COUNTRY", "").strip()
    if not raw:
        return None
    if len(raw) == 2:
        return _country_from_iso2(raw) or raw
    return raw


def listing_dedupe_key(norm_url: str, region_label: str | None) -> str:
    """Unique harvest identity: same product URL may exist per storefront country."""
    reg = (region_label or "global").strip().lower()
    reg = re.sub(r"[^a-z0-9]+", "-", reg).strip("-") or "global"
    return f"{norm_url}|{reg}"