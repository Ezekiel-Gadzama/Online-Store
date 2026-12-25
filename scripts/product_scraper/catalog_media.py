"""Per-product media folder layout and path helpers (``media/`` not ``images/``)."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import struct
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

MEDIA_DIR_NAME = "media"
LEGACY_IMAGES_DIR = "images"
MEDIA_PREFIX = f"{MEDIA_DIR_NAME}/"
LEGACY_PREFIX = f"{LEGACY_IMAGES_DIR}/"

_STEAM_APP_RE = re.compile(r"store\.steampowered\.com/app/(\d+)", re.I)
_OG_IMAGE_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image(?::src)?)["\'][^>]+content=["\']([^"\']+)["\']',
    re.I,
)
_OG_IMAGE_RE2 = re.compile(
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image(?::src)?)["\']',
    re.I,
)
_OG_VIDEO_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\']og:video(?::url)?["\'][^>]+content=["\']([^"\']+)["\']',
    re.I,
)
_VIDEO_SRC_RE = re.compile(
    r'<(?:video[^>]+src|source)[^>]+src=["\']([^"\']+\.(?:mp4|webm))["\']',
    re.I,
)
_JSONLD_IMAGE_RE = re.compile(r'"image"\s*:\s*"([^"]+)"', re.I)


def media_rel(filename: str) -> str:
    return f"{MEDIA_PREFIX}{filename}"


def rewrite_path_list(paths: list | None) -> list[str]:
    if not paths:
        return []
    out: list[str] = []
    for p in paths:
        if not isinstance(p, str):
            continue
        p = p.strip()
        if p.startswith(LEGACY_PREFIX):
            p = MEDIA_PREFIX + p[len(LEGACY_PREFIX) :]
        out.append(p)
    return out


def apply_media_paths_to_doc(doc: dict[str, Any]) -> bool:
    """Normalize ``images`` / ``videos`` / yandex pictures to ``media/`` prefixes."""
    changed = False
    imgs = doc.get("images")
    if isinstance(imgs, list):
        new_imgs = rewrite_path_list(imgs)
        if new_imgs != imgs:
            doc["images"] = new_imgs
            changed = True
    vids = doc.get("videos")
    if isinstance(vids, list):
        new_vids = rewrite_path_list(vids)
        if new_vids != vids:
            doc["videos"] = new_vids
            changed = True
    yo = doc.get("yandex_offer")
    if isinstance(yo, dict) and isinstance(yo.get("pictures"), list):
        new_pics = rewrite_path_list(yo["pictures"])
        if new_pics != yo["pictures"]:
            yo["pictures"] = new_pics
            changed = True
    return changed


def migrate_product_dir(product_dir: Path, *, dry_run: bool = False) -> dict[str, int]:
    """Rename ``images/`` → ``media/`` and merge files if both exist."""
    stats = {"renamed_dir": 0, "merged_files": 0, "json_fixed": 0}
    legacy = product_dir / LEGACY_IMAGES_DIR
    media = product_dir / MEDIA_DIR_NAME
    pf = product_dir / "product.json"

    if legacy.is_dir():
        if not media.exists():
            if not dry_run:
                legacy.rename(media)
            stats["renamed_dir"] = 1
        else:
            if not dry_run:
                media.mkdir(parents=True, exist_ok=True)
                for f in legacy.iterdir():
                    if not f.is_file():
                        continue
                    dest = media / f.name
                    if dest.exists():
                        dest = media / f"{f.stem}_{hashlib.md5(f.name.encode()).hexdigest()[:6]}{f.suffix}"
                    shutil.move(str(f), str(dest))
                    stats["merged_files"] += 1
                try:
                    legacy.rmdir()
                except OSError:
                    pass
            else:
                stats["merged_files"] += sum(1 for x in legacy.iterdir() if x.is_file())

    if pf.is_file():
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            doc = None
        if isinstance(doc, dict) and apply_media_paths_to_doc(doc):
            stats["json_fixed"] = 1
            if not dry_run:
                pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return stats


def image_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return int(w), int(h)
            if marker in (0xD8, 0xD9):
                break
            seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
            i += 2 + seg_len
        return None
    if data[:4] == b"RIFF" and len(data) >= 30 and data[8:12] == b"WEBP":
        # VP8X chunk
        if data[12:16] == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return w, h
    return None


def is_image_data_usable(data: bytes, *, min_w: int = 320, min_h: int = 200) -> bool:
    dims = image_dimensions(data)
    if dims is None:
        return len(data) >= 8_000
    w, h = dims
    return w >= min_w and h >= min_h


def abs_url(base: str, ref: str) -> str:
    ref = (ref or "").strip()
    if not ref:
        return ""
    if ref.startswith("//"):
        return "https:" + ref
    if urlparse(ref).scheme:
        return ref
    return urljoin(base, ref)


def extract_page_media_urls(html: str, page_url: str) -> tuple[list[str], list[str]]:
    images: list[str] = []
    videos: list[str] = []
    for rx in (_OG_IMAGE_RE, _OG_IMAGE_RE2):
        for m in rx.finditer(html):
            u = abs_url(page_url, m.group(1))
            if u and u not in images:
                images.append(u)
    for m in _OG_VIDEO_RE.finditer(html):
        u = abs_url(page_url, m.group(1))
        if u and u not in videos:
            videos.append(u)
    for m in _VIDEO_SRC_RE.finditer(html):
        u = abs_url(page_url, m.group(1))
        if u and u not in videos:
            videos.append(u)
    for m in _JSONLD_IMAGE_RE.finditer(html):
        u = abs_url(page_url, m.group(1))
        if u and u not in images:
            images.append(u)
    return images, videos


def steam_app_ids_from_text(*parts: str | None) -> list[int]:
    ids: list[int] = []
    for blob in parts:
        if not blob:
            continue
        for m in _STEAM_APP_RE.finditer(blob):
            appid = int(m.group(1))
            if appid not in ids:
                ids.append(appid)
    return ids


def steam_media_urls(appid: int, get_json) -> tuple[list[str], list[str]]:
    """Official Steam Store API — screenshots and trailer MP4/WebM."""
    images: list[str] = []
    videos: list[str] = []
    try:
        j = get_json(
            f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=us&l=en",
            timeout=45,
        )
        block = j.get(str(appid)) or {}
        if not block.get("success"):
            return images, videos
        data = block.get("data") or {}
        header = data.get("header_image")
        if header:
            images.append(header)
        lib = data.get("library_hero") or data.get("background")
        if lib:
            images.append(lib)
        for shot in data.get("screenshots") or []:
            u = shot.get("path_full")
            if u and u not in images:
                images.append(u)
        for mv in data.get("movies") or []:
            thumb = mv.get("thumbnail")
            if isinstance(thumb, str) and thumb.startswith("http") and thumb not in images:
                images.append(thumb)
            added = False
            for key in ("mp4", "webm"):
                bag = mv.get(key) or {}
                if not isinstance(bag, dict):
                    continue
                u = bag.get("max") or bag.get("480")
                if u and u not in videos:
                    videos.append(u)
                    added = True
                    break
            if not added:
                for key in ("dash_h264", "hls_h264"):
                    u = mv.get(key)
                    if isinstance(u, str) and u.startswith("http") and u not in videos:
                        videos.append(u)
                        break
    except Exception:
        pass
    base = f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}"
    for suffix in ("library_600x900.jpg", "header.jpg", "capsule_616x353.jpg"):
        u = f"{base}/{suffix}"
        if u not in images:
            images.append(u)
    return images, videos


def eneba_gallery_urls(doc: dict[str, Any], fetch_page, extract_apollo, parse_product) -> list[str]:
    slug = (doc.get("eneba_slug") or "").strip()
    if not slug:
        url = (doc.get("eneba_url") or doc.get("source_url") or "").strip()
        if "eneba.com/" in url:
            slug = url.rstrip("/").split("eneba.com/")[-1].split("?")[0]
    if not slug:
        return []
    try:
        html = fetch_page(f"https://www.eneba.com/us/{slug}")
        apollo = extract_apollo(html)
        if not apollo:
            return []
        p = parse_product(apollo)
        if not p:
            return []
        urls: list[str] = []
        if p.get("cover"):
            urls.append(p["cover"])
        for u in p.get("gallery") or []:
            if u not in urls:
                urls.append(u)
        return urls[:24]
    except Exception:
        return []


def gather_media_candidates(
    doc: dict[str, Any],
    *,
    fetch_page,
    get_json,
    extract_apollo,
    parse_product,
    fetch_html=None,
    max_listing_pages: int = 2,
) -> tuple[list[str], list[str]]:
    """Collect remote image/video URLs for one catalog product."""
    images: list[str] = []
    videos: list[str] = []

    def add_img(u: str | None) -> None:
        u = (u or "").strip()
        if u and u not in images:
            images.append(u)

    def add_vid(u: str | None) -> None:
        u = (u or "").strip()
        if u and u not in videos:
            videos.append(u)

    add_img(doc.get("image_source_url"))
    for u in eneba_gallery_urls(doc, fetch_page, extract_apollo, parse_product):
        add_img(u)

    page_urls: list[str] = []
    for key in ("source_url", "eneba_url"):
        u = doc.get(key)
        if isinstance(u, str) and u.startswith("http"):
            page_urls.append(u)
    pl = doc.get("purchase_links")
    if isinstance(pl, list):
        for link in pl[:6]:
            if isinstance(link, dict):
                u = link.get("url")
                if isinstance(u, str) and u.startswith("http"):
                    page_urls.append(u)

    _html_get = fetch_html or fetch_page
    seen_pages: set[str] = set()
    for page_url in page_urls[:max_listing_pages]:
        norm = page_url.split("#")[0].rstrip("/").lower()
        if norm in seen_pages:
            continue
        seen_pages.add(norm)
        if "store.steampowered.com" in norm:
            continue
        try:
            html = _html_get(page_url)
            pi, pv = extract_page_media_urls(html, page_url)
            for u in pi:
                add_img(u)
            for u in pv:
                add_vid(u)
        except Exception:
            continue

    blob_parts = [
        doc.get("source_url"),
        doc.get("eneba_url"),
        json.dumps(doc.get("purchase_links") or [])[:4000],
    ]
    for appid in steam_app_ids_from_text(*blob_parts):
        si, sv = steam_media_urls(appid, get_json)
        for u in si:
            add_img(u)
        for u in sv:
            add_vid(u)

    return images[:30], videos[:4]