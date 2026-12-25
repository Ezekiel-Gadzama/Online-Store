"""Union resume done_keys vs catalog unique_keys; write remaining one-per-line."""
from __future__ import annotations

import json
import sys
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1]
if str(_PKG) not in sys.path:
    sys.path.insert(0, str(_PKG))

from paths import DATA_DIR, iter_product_json_files  # noqa: E402


def main() -> None:
    done: set[str] = set()
    for name in (
        "eneba_link_attach_resume.json",
        "eneba_link_attach_resume_w0.json",
        "eneba_link_attach_resume_w1.json",
    ):
        p = DATA_DIR / name
        if not p.is_file():
            continue
        st = json.loads(p.read_text(encoding="utf-8"))
        dk = st.get("done_keys") or []
        print(f"{name}: {len(dk)} done_keys")
        done |= set(dk)
    print(f"union done_keys: {len(done)}")

    all_keys: set[str] = set()
    files = iter_product_json_files()
    print(f"catalog product.json files: {len(files)}")
    for i, pf in enumerate(files, 1):
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
            key = doc.get("unique_key") or str(pf)
        except Exception:
            key = str(pf)
        all_keys.add(key)
        if i % 2000 == 0:
            print(f"  scanned {i}/{len(files)}", flush=True)

    print(f"catalog unique keys: {len(all_keys)}")
    remaining = sorted(all_keys - done)
    print(f"remaining: {len(remaining)}")

    out = DATA_DIR / "eneba_attach_remaining_keys.txt"
    out.write_text("\n".join(remaining) + ("\n" if remaining else ""), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()