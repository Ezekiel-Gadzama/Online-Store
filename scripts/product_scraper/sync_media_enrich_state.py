"""Merge media enrich done_keys between laptop and VPS (no duplicate enrich)."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from paths import DATA_DIR  # noqa: E402

MERGED = DATA_DIR / "media_enrich_done_merged.json"
REPO = Path(__file__).resolve().parents[2]
VPS_SYNC = REPO / "_tmp" / "vps_sync_media_state.py"


def _load_keys(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return set()
    keys = data.get("done_keys")
    return set(keys) if isinstance(keys, list) else set()


def _local_union() -> set[str]:
    names = ["media_enrich_resume.json"] + [f"media_enrich_resume_w{i}.json" for i in range(16)]
    out: set[str] = set()
    for name in names:
        out |= _load_keys(DATA_DIR / name)
    return out


def _remote_union() -> set[str]:
    if not VPS_SYNC.is_file():
        return set()
    import subprocess

    py = os.environ.get(
        "OS_SUPPLY_PYTHON",
        r"C:\Users\ezeki\AppData\Local\Temp\os-supply-py\Scripts\python.exe",
    )
    r = subprocess.run(
        [py, str(VPS_SYNC)],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        timeout=120,
    )
    if r.returncode != 0:
        print("vps sync keys failed:", (r.stderr or r.stdout)[:500], file=sys.stderr)
        return set()
    try:
        data = json.loads(r.stdout)
        return set(data.get("done_keys") or [])
    except Exception:
        return set()


def merge_and_write() -> int:
    merged = _local_union() | _remote_union()
    payload = {
        "done_keys": sorted(merged),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MERGED.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if VPS_SYNC.is_file():
        import subprocess

        py = os.environ.get(
            "OS_SUPPLY_PYTHON",
            r"C:\Users\ezeki\AppData\Local\Temp\os-supply-py\Scripts\python.exe",
        )
        subprocess.run(
            [py, str(REPO / "_tmp" / "vps_push_media_merged.py")],
            cwd=str(REPO),
            timeout=120,
            check=False,
        )
    return len(merged)


def main() -> None:
    n = merge_and_write()
    print(f"media_enrich_merged done_keys={n} -> {MERGED}")


if __name__ == "__main__":
    main()