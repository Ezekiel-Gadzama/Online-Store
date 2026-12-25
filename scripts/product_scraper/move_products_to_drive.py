"""Move repo products/ tree to another drive; leave a junction at the original path.

  python move_products_to_drive.py D:\\Online Store\\products
  python move_products_to_drive.py D:\\Online Store\\products --dry-run
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PRODUCTS_DIR, REPO_ROOT


def _is_junction(path: Path) -> bool:
    try:
        import stat

        st = path.lstat()
        return bool(st.st_mode & stat.S_IFLNK) or (hasattr(path, "is_junction") and path.is_junction())
    except Exception:
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dest", type=Path, help="Target folder (e.g. D:\\Online Store\\products)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    src = PRODUCTS_DIR
    dest = args.dest.resolve()
    if _is_junction(src):
        print(f"Already linked: {src} -> (junction)")
        return
    if not src.is_dir():
        print(f"Missing source: {src}")
        sys.exit(1)
    if dest.exists() and any(dest.iterdir()):
        print(f"Destination not empty: {dest}")
        sys.exit(1)

    print(f"Move {src} -> {dest}")
    if args.dry_run:
        return

    dest.parent.mkdir(parents=True, exist_ok=True)
    # shutil.move works across drives for whole tree
    if dest.exists():
        dest.rmdir()
    shutil.move(str(src), str(dest))
    link = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(src), str(dest)],
        capture_output=True,
        text=True,
    )
    if link.returncode != 0:
        print("mklink failed; moving back:", link.stderr or link.stdout)
        if not src.exists():
            shutil.move(str(dest), str(src))
        sys.exit(link.returncode)
    root_file = REPO_ROOT / ".products_root"
    root_file.write_text(str(dest) + "\n", encoding="utf-8")
    print(f"OK junction {src} -> {dest}")
    print(f"Wrote {root_file}")


def remove_repo_junction_only() -> None:
    """Drop C: junction when `.products_root` points at D: (data stays on D:)."""
    src = REPO_ROOT / "products"
    root_file = REPO_ROOT / ".products_root"
    if not root_file.is_file():
        print("Missing .products_root; not removing anything.")
        sys.exit(1)
    target = Path(root_file.read_text(encoding="utf-8").splitlines()[0].strip()).resolve()
    if not target.is_dir():
        print(f"Target missing: {target}")
        sys.exit(1)
    if not src.exists():
        print("No repo products/ link.")
        return
    if not _is_junction(src):
        print(f"products/ is a normal folder, not a junction: {src}")
        sys.exit(1)
    src.rmdir()
    print(f"Removed junction {src} (catalog remains at {target})")


if __name__ == "__main__":
    import sys as _sys

    if len(_sys.argv) >= 2 and _sys.argv[1] == "--remove-junction":
        remove_repo_junction_only()
    else:
        main()