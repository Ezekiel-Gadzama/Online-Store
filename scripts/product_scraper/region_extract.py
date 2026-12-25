"""Extract region / country signals from product text (title, description, reviews)."""
from __future__ import annotations

import re
from typing import Any

# ISO-like labels we map to a stable activation_country slug for unique_key
_COUNTRY_ALIASES: dict[str, str] = {
    "turkey": "Turkey",
    "türkiye": "Turkey",
    "turkiye": "Turkey",
    "turkish": "Turkey",
    "egypt": "Egypt",
    "egyptian": "Egypt",
    "united states": "United States",
    "usa": "United States",
    " u.s.": " United States ",
    "north america": "United States",
    "united kingdom": "United Kingdom",
    " uk ": "United Kingdom",
    "great britain": "United Kingdom",
    "germany": "Germany",
    "deutschland": "Germany",
    "france": "France",
    "brazil": "Brazil",
    "brasil": "Brazil",
    "india": "India",
    "russia": "Russia",
    "россия": "Russia",
    "global": "Global",
    "worldwide": "Global",
    "region free": "Global",
    "region-free": "Global",
    "steam global": "Global",
    "europe": "Europe",
    " european union": "Europe",
    "european": "Europe",
    "australia": "Australia",
    "canada": "Canada",
    "mexico": "Mexico",
    "poland": "Poland",
    "argentina": "Argentina",
    " saudi": "Saudi Arabia",
    "uae": "United Arab Emirates",
    "dubai": "United Arab Emirates",
    "nigeria": "Nigeria",
    "south africa": "South Africa",
    "japan": "Japan",
    "south korea": "South Korea",
    "korea": "South Korea",
    "china": "China",
    "hong kong": "Hong Kong",
    "taiwan": "Taiwan",
    "indonesia": "Indonesia",
    "malaysia": "Malaysia",
    "philippines": "Philippines",
    "thailand": "Thailand",
    "vietnam": "Vietnam",
    "ukraine": "Ukraine",
    "kazakhstan": "Kazakhstan",
    "austria": "Austria",
    "belgium": "Belgium",
    "netherlands": "Netherlands",
    "spain": "Spain",
    "italy": "Italy",
    "portugal": "Portugal",
    "switzerland": "Switzerland",
    "sweden": "Sweden",
    "norway": "Norway",
    "denmark": "Denmark",
    "finland": "Finland",
    "ireland": "Ireland",
    "new zealand": "New Zealand",
    "colombia": "Colombia",
    "chile": "Chile",
    "peru": "Peru",
}

_AVAILABLE_IN = re.compile(
    r"(?:available in|valid in|works in|redeem(?:able)? in|for use in|region:?"
    r"|активац(?:ия)? в|доступн[оа] в|только в|only in)\s*"
    r"([a-zA-Z\u00c0-\u024f\u0400-\u04ff /,&\-]{2,40})",
    re.I,
)

_PARENS_REGION = re.compile(
    r"\(([^)]{2,60}(?:only|region|turkey|egypt|global|eu|europe|usa|uk)[^)]{0,40})\)",
    re.I,
)

_FLAG_ONLY = re.compile(r"\b(only|exclusive)\s+(?:for\s+)?([a-zA-Z\u0400-\u04ff ]{3,30})\b", re.I)


def _norm_blob(parts: list[str | None]) -> str:
    return re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()


# Uppercase only — avoids matching English words like "in", "us" inside prose.
_ISO_WORD = re.compile(
    r"(?<![A-Za-z])(TR|EG|US|USA|UK|DE|FR|BR|RU|EU|AU|CA|MX|PL|AR|AE|NG|ZA|JP|KR|CN|HK|TW|ID|MY|PH|TH|VN|UA|KZ|AT|BE|NL|ES|IT|PT|CH|SE|NO|DK|FI|IE|NZ|CO|CL|PE)(?![A-Za-z])",
)
_ISO_MAP = {
    "TR": "Turkey", "EG": "Egypt", "US": "United States", "USA": "United States",
    "UK": "United Kingdom", "DE": "Germany", "FR": "France", "BR": "Brazil",
    "RU": "Russia", "EU": "Europe", "AU": "Australia", "CA": "Canada",
    "MX": "Mexico", "PL": "Poland", "JP": "Japan", "KR": "South Korea", "CN": "China",
}


def _match_aliases(blob: str) -> list[str]:
    low = f" {blob.lower()} "
    found: list[str] = []
    seen: set[str] = set()
    for code in _ISO_WORD.findall(blob):
        label = _ISO_MAP.get(code.upper())
        if label and label not in seen:
            seen.add(label)
            found.append(label)
    for key, label in _COUNTRY_ALIASES.items():
        token = key.strip().lower()
        if len(token) < 3:
            continue
        pat = r"(?<![a-z])" + re.escape(token) + r"(?![a-z])"
        if re.search(pat, low) and label not in seen:
            seen.add(label)
            found.append(label)
    for m in _AVAILABLE_IN.finditer(blob):
        chunk = m.group(1)
        for part in re.split(r"[,/&]", chunk):
            part = part.strip().lower()
            if not part:
                continue
            for key, label in _COUNTRY_ALIASES.items():
                if key.strip() in f" {part} " or part == key.strip():
                    if label not in seen:
                        seen.add(label)
                        found.append(label)
    for m in _PARENS_REGION.finditer(blob):
        sub = _match_aliases(m.group(1))
        for label in sub:
            if label not in seen:
                seen.add(label)
                found.append(label)
    for m in _FLAG_ONLY.finditer(blob):
        sub = _match_aliases(m.group(2))
        for label in sub:
            if label not in seen:
                seen.add(label)
                found.append(label)
    return found


def extract_region_signals(
    *,
    name: str | None = None,
    description: str | None = None,
    reviews: list[str] | None = None,
    seller_text: str | None = None,
    extra: str | None = None,
    narrative: str | None = None,
) -> dict[str, Any]:
    """Return region_signals dict and suggested activation_country / region."""
    review_blob = " ".join(reviews or [])
    region_blob = _norm_blob([name, description, review_blob, seller_text, extra])
    blob = region_blob
    if narrative and len(narrative) > 200:
        blob = region_blob
    else:
        blob = _norm_blob([name, description, review_blob, seller_text, extra, narrative])
    countries = _match_aliases(blob)
    if not countries and description:
        countries = _match_aliases(description)
    if "Global" in countries and len(countries) > 1:
        countries = [c for c in countries if c != "Global"]
    activation = countries[0] if len(countries) == 1 else None
    region = activation or (countries[0] if countries else "Global")
    if len(countries) > 1 and "Europe" in countries:
        region = "Europe"
        activation = None
    signals: dict[str, Any] = {
        "countries_mentioned": countries,
        "activation_country": activation,
        "region_label": region,
        "source_excerpt": blob[:500] if blob else "",
    }
    phrases = []
    for m in _AVAILABLE_IN.finditer(blob):
        phrases.append(m.group(0).strip()[:120])
    if phrases:
        signals["available_in_phrases"] = phrases[:5]
    return signals


def activation_country_for_key(signals: dict[str, Any] | None, fallback_region: str | None) -> str:
    if signals and signals.get("activation_country"):
        return str(signals["activation_country"])
    if signals and signals.get("region_label"):
        return str(signals["region_label"])
    return fallback_region or "Global"


def regions_from_doc(doc: dict) -> tuple[str, list[str]]:
    """Resolve primary region and regions list for a product.json document."""
    sig = doc.get("region_signals")
    if isinstance(sig, dict) and sig.get("countries_mentioned"):
        countries = list(sig["countries_mentioned"])
        primary = sig.get("activation_country") or sig.get("region_label") or doc.get("region") or "Global"
        return primary, countries
    return doc.get("region") or "Global", list(doc.get("regions") or [])


def crossref_region_token(doc: dict) -> str:
    """Short token to append to crossref search queries."""
    sig = doc.get("region_signals") if isinstance(doc.get("region_signals"), dict) else {}
    ac = sig.get("activation_country") or doc.get("activation_country") or doc.get("region")
    if not ac or str(ac).lower() in ("global", "worldwide", "region free"):
        return ""
    return str(ac)


def region_compatible(doc: dict, hit_name: str, hit_description: str | None = None) -> bool:
    """False when doc region and hit clearly disagree."""
    want = activation_country_for_key(
        doc.get("region_signals") if isinstance(doc.get("region_signals"), dict) else None,
        doc.get("region"),
    )
    if not want or want.lower() in ("global", "europe"):
        return True
    blob = _norm_blob([hit_name, hit_description])
    hits = _match_aliases(blob)
    if not hits:
        return True
    if want in hits:
        return True
    if "Global" in hits:
        return True
    # same macro region
    if want == "Europe" and "Europe" in hits:
        return True
    if len(hits) == 1 and hits[0] != want:
        return False
    return True


def collect_text_from_doc(doc: dict) -> tuple[str, str, list[str], str]:
    name = doc.get("name") or ""
    yd = doc.get("yandex_offer") if isinstance(doc.get("yandex_offer"), dict) else {}
    description = "\n".join(
        x
        for x in (
            doc.get("listing_body"),
            doc.get("source_description"),
            doc.get("listing_description"),
            doc.get("notes"),
        )
        if x
    )
    # Do not scan long Eneba narrative in yandex_offer.description for region (false positives).
    if not doc.get("listing_body") and yd.get("description"):
        tail = yd.get("description") or ""
        if "\nPlatform:" in tail:
            description = tail.split("\nPlatform:", 1)[-1] + "\n" + description
        elif len(tail) < 400:
            description = tail + "\n" + description
    reviews = []
    for key in ("review_snippets", "yandex_reviews", "market_reviews"):
        val = doc.get(key)
        if isinstance(val, list):
            reviews.extend(str(x) for x in val[:20])
    seller = doc.get("seller_name") or doc.get("source_store") or ""
    return name, description, reviews, seller