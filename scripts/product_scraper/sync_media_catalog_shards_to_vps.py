"""Push product.json for VPS media shards (7–8 of 9) so VPS workers have rows to enrich."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from catalog_fields import has_eneba_link, is_wildberries_stub_listing  # noqa: E402
from enrich_product_media import media_quota_met  # noqa: E402
from paths import DATA_DIR, PRODUCTS_DIR, iter_product_json_files  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
VPS_PUSH = REPO / "_tmp" / "vps_push_product_jsons.py"

SHARD_TOTAL = int(os.environ.get("MEDIA_ENRICH_SHARD_TOTAL", "9"))
VPS_SHARDS = tuple(
    int(x.strip())
    for x in os.environ.get("VPS_MEDIA_SHARDS", "7,8").split(",")
    if x.strip().isdigit()
)


def _shard(key: str) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest(), 16) % SHARD_TOTAL


def _merged_done() -> set[str]:
    p = DATA_DIR / "media_enrich_done_merged.json"
    if not p.is_file():
        return set()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return set(data.get("done_keys") or [])
    except Exception:
        return set()


def collect_paths(limit: int | None = None) -> list[tuple[str, Path]]:
    done = _merged_done()
    out: list[tuple[str, Path]] = []
    for pf in iter_product_json_files():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        key = doc.get("unique_key") or ""
        if not key or key in done:
            continue
        if not has_eneba_link(doc):
            continue
        if is_wildberries_stub_listing(doc):
            continue
        if _shard(key) not in VPS_SHARDS:
            continue
        if media_quota_met(pf.parent, doc):
            continue
        rel = pf.relative_to(PRODUCTS_DIR).as_posix()
        out.append((rel, pf))
        if limit is not None and len(out) >= limit:
            break
    return out


def main() -> None:
    batch = int(os.environ.get("VPS_CATALOG_SYNC_BATCH", "400"))
    paths = collect_paths(limit=batch)
    manifest = REPO / "_tmp" / "vps_catalog_shard_manifest.json"
    manifest.write_text(
        json.dumps({"files": [r for r, _ in paths]}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"vps_catalog_shard candidates={len(paths)} manifest={manifest}")
    if not paths or not VPS_PUSH.is_file():
        return
    import subprocess

    py = os.environ.get(
        "OS_SUPPLY_PYTHON",
        r"C:\Users\ezeki\AppData\Local\Temp\os-supply-py\Scripts\python.exe",
    )
    subprocess.run([py, str(VPS_PUSH), str(manifest)], cwd=str(REPO), timeout=600, check=False)


if __name__ == "__main__":
    main()