"""Filesystem layout for the web product scraper (see README.md)."""
from __future__ import annotations

import os
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PKG_ROOT.parent.parent
_PRODUCTS_ROOT_FILE = REPO_ROOT / ".products_root"


def resolve_products_dir() -> Path:
    """Catalog on disk: env, `.products_root`, or repo `products/` (junction or folder)."""
    override = os.environ.get("ONLINE_STORE_PRODUCTS", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if _PRODUCTS_ROOT_FILE.is_file():
        line = _PRODUCTS_ROOT_FILE.read_text(encoding="utf-8").splitlines()[0].strip()
        if line:
            p = Path(line).expanduser().resolve()
            if p.is_dir():
                return p
    legacy = REPO_ROOT / "products"
    return legacy.resolve() if legacy.is_dir() else legacy


PRODUCTS_DIR = resolve_products_dir()
DIGITAL_CATALOG_DIR_NAME = "Digital product"
PHYSICAL_CATALOG_DIR_NAME = "Physical product"
DIGITAL_CATALOG_DIR = PRODUCTS_DIR / DIGITAL_CATALOG_DIR_NAME
PHYSICAL_CATALOG_DIR = PRODUCTS_DIR / PHYSICAL_CATALOG_DIR_NAME

CATALOG_MIGRATION_MARKER = PRODUCTS_DIR / ".catalog_layout_v1"

STATE_ROOT = PKG_ROOT / "state"
DATA_DIR = STATE_ROOT / "data"
LOG_DIR = STATE_ROOT / "logs"
CONFIG_DIR = PKG_ROOT / "config"

_DATA_FILES = (
    "crossref_resume.json",
    "crossref_resume_full.json",
    "rekey_manifest.jsonl",
    "chrome_daemon.pid",
    "crossref.lock",
    "fx_rates.json",
    "pricing_meta.json",
    "slugs.json",
    "done_slugs.json",
    "stores.json",
    "stores_sheet.csv",
    "brand_ngn_prices.json",
)


def catalog_dir(kind: str = "digital") -> Path:
    k = (kind or "digital").strip().lower()
    if k in ("physical", "physical_product", PHYSICAL_CATALOG_DIR_NAME.lower()):
        return PHYSICAL_CATALOG_DIR
    return DIGITAL_CATALOG_DIR


def catalog_roots(*, include_legacy_flat: bool = True) -> list[Path]:
    roots: list[Path] = []
    for p in (DIGITAL_CATALOG_DIR, PHYSICAL_CATALOG_DIR):
        if p.is_dir():
            roots.append(p)
    if include_legacy_flat and PRODUCTS_DIR.is_dir():
        for child in PRODUCTS_DIR.iterdir():
            if not child.is_dir():
                continue
            if child.name in (DIGITAL_CATALOG_DIR_NAME, PHYSICAL_CATALOG_DIR_NAME):
                continue
            if child.name.startswith("."):
                continue
            roots.append(child)
    if not roots and PRODUCTS_DIR.is_dir():
        roots.append(PRODUCTS_DIR)
    return roots


def iter_product_json_files() -> list[Path]:
    """All product.json paths (digital + physical trees; avoids double-counting)."""
    files: list[Path] = []
    seen: set[Path] = set()
    if not PRODUCTS_DIR.is_dir():
        return files
    migrated = CATALOG_MIGRATION_MARKER.exists()
    for pf in PRODUCTS_DIR.rglob("product.json"):
        if pf in seen:
            continue
        rel = pf.relative_to(PRODUCTS_DIR)
        if not migrated:
            seen.add(pf)
            files.append(pf)
            continue
        if not rel.parts:
            continue
        top = rel.parts[0]
        if top in (DIGITAL_CATALOG_DIR_NAME, PHYSICAL_CATALOG_DIR_NAME):
            seen.add(pf)
            files.append(pf)
    return files


def ensure_layout() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    for name in _DATA_FILES:
        legacy = STATE_ROOT / name
        target = DATA_DIR / name
        if not legacy.is_file():
            continue
        if not target.exists():
            legacy.replace(target)
        elif legacy.stat().st_mtime > target.stat().st_mtime:
            target.unlink()
            legacy.replace(target)


def ensure_catalog_layout(*, migrate: bool = True) -> None:
    DIGITAL_CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    PHYSICAL_CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    if not migrate or CATALOG_MIGRATION_MARKER.exists():
        return
    if not PRODUCTS_DIR.is_dir():
        CATALOG_MIGRATION_MARKER.write_text("ok\n", encoding="utf-8")
        return
    skip = {DIGITAL_CATALOG_DIR_NAME, PHYSICAL_CATALOG_DIR_NAME}
    for child in list(PRODUCTS_DIR.iterdir()):
        if not child.is_dir() or child.name in skip or child.name.startswith("."):
            continue
        dest = DIGITAL_CATALOG_DIR / child.name
        if dest.exists():
            continue
        child.rename(dest)
    CATALOG_MIGRATION_MARKER.write_text("ok\n", encoding="utf-8")


def data_file(name: str) -> Path:
    ensure_layout()
    return DATA_DIR / name


def log_file(name: str) -> Path:
    ensure_layout()
    return LOG_DIR / name


def default_catalog_kind() -> str:
    return os.environ.get("CATALOG_KIND", "digital").strip().lower() or "digital"