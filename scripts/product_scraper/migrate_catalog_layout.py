"""Move legacy products/<Series>/… into products/Digital product/ and reset crossref resume."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from paths import (
    CATALOG_MIGRATION_MARKER,
    data_file,
    ensure_catalog_layout,
    ensure_layout,
)

if __name__ == "__main__":
    ensure_layout()
    was_migrated = CATALOG_MIGRATION_MARKER.exists()
    ensure_catalog_layout(migrate=True)
    if not was_migrated and CATALOG_MIGRATION_MARKER.exists():
        resume = data_file("crossref_resume.json")
        if resume.exists():
            try:
                data = json.loads(resume.read_text(encoding="utf-8"))
                last = data.get("last_file")
                if isinstance(last, str) and "Digital product" not in last:
                    p = Path(last)
                    parts = list(p.parts)
                    if "products" in parts:
                        i = parts.index("products")
                        data["last_file"] = str(
                            Path(*parts[: i + 1], "Digital product", *parts[i + 1 :])
                        )
                resume.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception:
                pass
        lock = data_file("crossref.lock")
        if lock.exists():
            lock.unlink()
        print(
            "Catalog migrated under products/Digital product/. "
            "Crossref resume kept (last_file path updated if needed)."
        )
    else:
        print("Catalog layout already up to date.")