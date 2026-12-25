"""Spotify / Netflix country matrix from local catalog + region_signals."""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from paths import DATA_DIR, iter_product_json_files, ensure_layout

REPORT_DIR = Path(__file__).resolve().parent / "state" / "reports"

# Resell supply shops (search / gift-card landing pages — verify redeem vs prepaid per country).
_SUPPLY_HINTS = {
    "Turkey": ["Startselect", "SEAGM", "Recharge.com"],
    "Egypt": ["Startselect", "SEAGM", "OffGamers"],
    "United States": ["Startselect", "Recharge.com", "SEAGM"],
    "United Kingdom": ["Startselect", "CDKeys", "Recharge.com"],
    "Germany": ["Startselect", "Instant Gaming", "MMOGA"],
    "Global": ["Startselect", "CDKeys", "Instant Gaming"],
}


def main() -> None:
    ensure_layout()
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    brands = ("spotify", "netflix")
    by_brand_country: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        blob = f"{doc.get('name','')} {doc.get('game','')} {doc.get('series','')}".lower()
        brand = next((b for b in brands if b in blob), None)
        if not brand:
            continue
        sig = doc.get("region_signals") if isinstance(doc.get("region_signals"), dict) else {}
        countries = sig.get("countries_mentioned") or [doc.get("activation_country") or doc.get("region") or "Global"]
        for c in countries:
            by_brand_country[brand][c].append(
                {
                    "name": doc.get("name"),
                    "source_url": doc.get("source_url"),
                    "source_store": doc.get("source_store"),
                    "unique_key": doc.get("unique_key"),
                    "path": str(pf.parent.relative_to(pf.parents[3])),
                }
            )

    md_lines = ["# Spotify / Netflix country matrix\n", "_Generated from local `product.json` region_signals._\n\n"]
    rows = []
    for brand in sorted(by_brand_country.keys()):
        md_lines.append(f"## {brand.title()}\n")
        for country in sorted(by_brand_country[brand].keys()):
            items = by_brand_country[brand][country]
            md_lines.append(f"### {country} ({len(items)} listings)\n")
            for it in items[:8]:
                md_lines.append(f"- {it['name']} — {it.get('source_store') or '?'} [{it.get('source_url') or 'no url'}]\n")
            supply = ", ".join(_SUPPLY_HINTS.get(country, _SUPPLY_HINTS["Global"]))
            md_lines.append(f"_Supply candidates: {supply}_\n\n")
            for it in items:
                rows.append({
                    **it,
                    "brand": brand,
                    "country": country,
                    "supply_shops": supply,
                    "redeem_type": "redeem_pin",
                })
        md_lines.append("\n")

    md_path = REPORT_DIR / "spotify_netflix_countries.md"
    csv_path = REPORT_DIR / "spotify_netflix_countries.csv"
    md_path.write_text("".join(md_lines), encoding="utf-8")
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"Wrote {md_path} and {csv_path} ({len(rows)} rows)")


if __name__ == "__main__":
    main()