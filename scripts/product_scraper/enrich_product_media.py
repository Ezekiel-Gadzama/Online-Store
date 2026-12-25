"""Download listing-quality images/videos into each product's ``media/`` folder."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import crossref
import scraper
from catalog_media import (
    LEGACY_PREFIX,
    MEDIA_DIR_NAME,
    MEDIA_PREFIX,
    apply_media_paths_to_doc,
    gather_media_candidates,
    image_dimensions,
    is_image_data_usable,
    media_rel,
    migrate_product_dir,
)
from media_enrich_search import (
    collect_web_images,
    download_steam_dash_preview,
    fetch_steam_movies,
    franchise_slug,
    steam_search_app_media,
)
from catalog_fields import has_eneba_link, is_wildberries_stub_listing
from paths import DATA_DIR, ensure_layout, iter_product_json_files

MIN_TOTAL_MEDIA = int(os.environ.get("MEDIA_ENRICH_MIN_TOTAL", "8"))
# Completion quota: >=MIN_TOTAL_MEDIA usable images (>=200px); video optional unless raised via env.
MIN_VIDEOS = int(os.environ.get("MEDIA_ENRICH_MIN_VIDEOS", "0"))
QUOTA_MIN_IMAGE_SIDE = 200
TARGET_IMAGES = int(os.environ.get("MEDIA_ENRICH_TARGET_IMAGES", "5"))
TARGET_VIDEOS = int(os.environ.get("MEDIA_ENRICH_TARGET_VIDEOS", "3"))
MAX_IMAGES = int(os.environ.get("MEDIA_ENRICH_MAX_IMAGES", str(max(TARGET_IMAGES, MIN_TOTAL_MEDIA))))
MAX_VIDEOS = int(os.environ.get("MEDIA_ENRICH_MAX_VIDEOS", str(TARGET_VIDEOS)))

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
_VIDEO_EXTS = {".mp4", ".webm", ".m4s"}


def _resume_path(worker_id: int | None) -> Path:
    if worker_id is None:
        return DATA_DIR / "media_enrich_resume.json"
    return DATA_DIR / f"media_enrich_resume_w{worker_id}.json"


def _lower_windows_priority() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        be_low = 0x00004000
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), be_low)
    except Exception:
        pass


def _franchise_cache_dir(doc: dict) -> Path:
    return DATA_DIR / "franchise_media" / franchise_slug(doc)


def _count_disk_media(product_dir: Path) -> tuple[int, int]:
    media_dir = product_dir / MEDIA_DIR_NAME
    if not media_dir.is_dir():
        return 0, 0
    imgs = vids = 0
    for p in media_dir.iterdir():
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext in _IMAGE_EXTS:
            imgs += 1
        elif ext in _VIDEO_EXTS:
            vids += 1
    return imgs, vids


def _is_quota_usable_image_file(path: Path) -> bool:
    try:
        data = path.read_bytes()[:65536]
    except OSError:
        return False
    dims = image_dimensions(data)
    if dims is None:
        return len(data) >= 8_000
    w, h = dims
    return w >= QUOTA_MIN_IMAGE_SIDE and h >= QUOTA_MIN_IMAGE_SIDE


def _count_usable_images(product_dir: Path) -> int:
    media_dir = product_dir / MEDIA_DIR_NAME
    if not media_dir.is_dir():
        return 0
    usable = 0
    for p in media_dir.iterdir():
        if not p.is_file() or p.suffix.lower() not in _IMAGE_EXTS:
            continue
        if _is_quota_usable_image_file(p):
            usable += 1
            if usable >= MIN_TOTAL_MEDIA:
                break
    return usable


def media_quota_met(product_dir: Path, doc: dict) -> bool:
    usable_imgs = _count_usable_images(product_dir)
    if usable_imgs >= MIN_TOTAL_MEDIA:
        _, vids = _count_disk_media(product_dir)
        listed_vids = len(rewrite_keep_local(doc.get("videos"), product_dir))
        return max(vids, listed_vids) >= MIN_VIDEOS
    listed_imgs = len(rewrite_keep_local(doc.get("images"), product_dir))
    listed_vids = len(rewrite_keep_local(doc.get("videos"), product_dir))
    return listed_imgs >= MIN_TOTAL_MEDIA and listed_vids >= MIN_VIDEOS


def _copy_franchise_cache(product_dir: Path, doc: dict, *, dry_run: bool) -> dict[str, int]:
    out = {"images_added": 0, "videos_added": 0}
    if media_quota_met(product_dir, doc):
        return out
    cache = _franchise_cache_dir(doc)
    if not cache.is_dir():
        return out
    media_dir = product_dir / MEDIA_DIR_NAME
    if not dry_run:
        media_dir.mkdir(parents=True, exist_ok=True)
    local_images: list[str] = rewrite_keep_local(doc.get("images"), product_dir)
    local_videos: list[str] = rewrite_keep_local(doc.get("videos"), product_dir)
    for src in sorted(cache.iterdir()):
        if not src.is_file():
            continue
        ext = src.suffix.lower()
        if ext in _IMAGE_EXTS and len(local_images) >= MAX_IMAGES:
            continue
        if ext in _VIDEO_EXTS and len(local_videos) >= MAX_VIDEOS:
            continue
        dest_name = src.name
        if dry_run:
            rel = media_rel(dest_name)
            if ext in _VIDEO_EXTS and rel not in local_videos:
                local_videos.append(rel)
                out["videos_added"] += 1
            elif ext in _IMAGE_EXTS and rel not in local_images:
                local_images.append(rel)
                out["images_added"] += 1
            continue
        dest = media_dir / dest_name
        if dest.exists():
            continue
        try:
            os.link(src, dest)
        except OSError:
            shutil.copy2(src, dest)
        rel = media_rel(dest_name)
        if ext in _VIDEO_EXTS and rel not in local_videos:
            local_videos.append(rel)
            out["videos_added"] += 1
        elif ext in _IMAGE_EXTS and rel not in local_images:
            local_images.append(rel)
            out["images_added"] += 1
    return out


def _update_franchise_cache(product_dir: Path, doc: dict) -> None:
    imgs, vids = _count_disk_media(product_dir)
    if imgs + vids < MIN_TOTAL_MEDIA or vids < MIN_VIDEOS:
        return
    cache = _franchise_cache_dir(doc)
    cache.mkdir(parents=True, exist_ok=True)
    media_dir = product_dir / MEDIA_DIR_NAME
    if not media_dir.is_dir():
        return
    for src in media_dir.iterdir():
        if not src.is_file():
            continue
        dest = cache / src.name
        if dest.exists():
            continue
        try:
            os.link(src, dest)
        except OSError:
            shutil.copy2(src, dest)


def _product_partition(key: str, worker_id: int, worker_count: int) -> bool:
    if worker_count <= 1:
        return True
    bucket = int(hashlib.sha256(key.encode("utf-8")).hexdigest(), 16) % worker_count
    return bucket == worker_id


def _shard_for_key(key: str, shard_total: int) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest(), 16) % shard_total


def _key_owned_by_worker(
    key: str,
    worker_id: int | None,
    worker_count: int,
) -> bool:
    shard_total = int(os.environ.get("MEDIA_ENRICH_SHARD_TOTAL", "0") or "0")
    if shard_total > 1 and worker_id is not None:
        shard_id = int(os.environ.get("MEDIA_ENRICH_SHARD_ID", str(worker_id)))
        return _shard_for_key(key, shard_total) == shard_id
    if worker_id is not None and worker_count > 1:
        return _product_partition(key, worker_id, worker_count)
    return True


def _merged_done_path() -> Path:
    return DATA_DIR / "media_enrich_done_merged.json"


def _load_merged_done_keys() -> set[str]:
    path = _merged_done_path()
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        keys = data.get("done_keys")
        return set(keys) if isinstance(keys, list) else set()
    except Exception:
        return set()


def _get_json(url, timeout=45):
    return json.loads(scraper.http_get(url, timeout=timeout).decode("utf-8", "ignore"))


def _fetch_html_quick(url: str, timeout: int = 25) -> str:
    return scraper.http_get(url, timeout=timeout).decode("utf-8", "ignore")


def _guess_ext(data: bytes, url: str, default: str) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF":
        return ".webp"
    if data[:4] == b"\x00\x00\x00" or b"ftyp" in data[4:12]:
        if b"webm" in data[:32].lower():
            return ".webm"
        return ".mp4"
    path = url.split("?", 1)[0].lower()
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".webm"):
        if path.endswith(ext):
            return ext if ext != ".jpeg" else ".jpg"
    return default


def _download_image(url: str, dest_dir: Path, stem: str) -> str | None:
    try:
        data = scraper.http_get(url, timeout=60)
        if not is_image_data_usable(data):
            return None
        ext = _guess_ext(data, url, ".jpg")
        fn = f"{stem}{ext}"
        (dest_dir / fn).write_bytes(data)
        return fn
    except Exception:
        return None


def _download_video(url: str, dest_dir: Path, stem: str) -> str | None:
    try:
        data = scraper.http_get(url, timeout=120)
        if len(data) < 20_000:
            return None
        ext = _guess_ext(data, url, ".mp4")
        fn = f"{stem}{ext}"
        (dest_dir / fn).write_bytes(data)
        return fn
    except Exception:
        return None


def _url_key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8", "ignore")).hexdigest()[:16]


def _load_resume(path: Path) -> dict:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"done_keys": [], "stats": {}}


def _save_resume(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _append_enrich_log(line: str) -> None:
    path = os.environ.get("MEDIA_ENRICH_LOG", "").strip()
    if not path:
        return
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _should_skip(product_dir: Path, doc: dict, *, skip_if_exists: bool) -> bool:
    if not skip_if_exists:
        return False
    media_dir = product_dir / MEDIA_DIR_NAME
    if not media_dir.is_dir():
        return False
    existing = [
        p
        for p in media_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif"}
    ]
    if len(existing) < 1:
        return False
    imgs = doc.get("images") or []
    return bool(imgs) and all(
        isinstance(x, str) and x.startswith(MEDIA_PREFIX) for x in imgs
    )


def _download_dash_movie(movie: dict, dest_dir: Path, stem: str) -> str | None:
    data = download_steam_dash_preview(movie)
    if not data:
        return None
    fn = f"{stem}.mp4"
    (dest_dir / fn).write_bytes(data)
    return fn


def enrich_one(
    product_dir: Path,
    doc: dict,
    *,
    dry_run: bool,
    skip_if_exists: bool,
    skip_if_sufficient: bool,
    web_search: bool,
) -> dict[str, int]:
    out = {"images_added": 0, "videos_added": 0, "skipped": 0}
    if skip_if_sufficient and media_quota_met(product_dir, doc):
        out["skipped"] = 1
        return out
    if _should_skip(product_dir, doc, skip_if_exists=skip_if_exists):
        out["skipped"] = 1
        return out

    migrate_product_dir(product_dir, dry_run=dry_run)
    cache_stats = _copy_franchise_cache(product_dir, doc, dry_run=dry_run)
    out["images_added"] += cache_stats.get("images_added", 0)
    out["videos_added"] += cache_stats.get("videos_added", 0)
    if skip_if_sufficient and media_quota_met(product_dir, doc):
        out["skipped"] = 1
        return out
    media_dir = product_dir / MEDIA_DIR_NAME
    if not dry_run:
        media_dir.mkdir(parents=True, exist_ok=True)

    # Keep files already on disk referenced in JSON
    local_images: list[str] = []
    local_videos: list[str] = []
    for rel in rewrite_keep_local(doc.get("images"), product_dir):
        if rel not in local_images:
            local_images.append(rel)
    for rel in rewrite_keep_local(doc.get("videos"), product_dir):
        if rel not in local_videos:
            local_videos.append(rel)

    usable_on_disk = 0 if dry_run else _count_usable_images(product_dir)
    if not dry_run and usable_on_disk < MIN_TOTAL_MEDIA and len(local_images) >= MAX_IMAGES:
        local_images = [
            rel
            for rel in local_images
            if _is_quota_usable_image_file(product_dir / rel.replace("/", os.sep))
        ]
        usable_on_disk = _count_usable_images(product_dir)

    use_eneba = os.environ.get("MEDIA_ENRICH_ENEBA", "1").strip() not in ("0", "false", "no")
    fetch_page = scraper.fetch_page if use_eneba else lambda _url, timeout=45: ""
    remote_images, remote_videos = gather_media_candidates(
        doc,
        fetch_page=fetch_page,
        fetch_html=_fetch_html_quick,
        get_json=_get_json,
        extract_apollo=scraper.extract_apollo,
        parse_product=scraper.parse_product,
        max_listing_pages=int(os.environ.get("MEDIA_ENRICH_MAX_PAGES", "2")),
    )
    si, sv = steam_search_app_media(doc, get_json=_get_json, steam_search=crossref.steam_search)
    for u in si:
        if u not in remote_images:
            remote_images.append(u)
    for u in sv:
        if u not in remote_videos:
            remote_videos.append(u)

    need_images = max(0, MIN_TOTAL_MEDIA - usable_on_disk)
    need_images = max(need_images, TARGET_IMAGES - len(local_images))
    need_videos = max(0, TARGET_VIDEOS - len(local_videos))
    img_cap = MAX_IMAGES
    if usable_on_disk < MIN_TOTAL_MEDIA:
        img_cap = MAX_IMAGES + max(0, MIN_TOTAL_MEDIA - usable_on_disk)
    if web_search and (need_images > 0 or need_videos > 0):
        force_web = os.environ.get("MEDIA_ENRICH_FORCE_WEB_SEARCH", "").strip() in (
            "1",
            "true",
            "yes",
        )
        skip_web = (
            not force_web
            and has_eneba_link(doc)
            and need_images > 0
            and len(remote_images) >= need_images
        )
        if not skip_web:
            for u in collect_web_images(doc):
                if u not in remote_images:
                    remote_images.append(u)

    seen_url: set[str] = set()
    img_i = len(local_images)
    for url in remote_images:
        if len(local_images) >= img_cap:
            break
        uk = _url_key(url)
        if uk in seen_url:
            continue
        seen_url.add(uk)
        stem = "cover" if not local_images else f"image_{img_i + 1:02d}"
        if dry_run:
            local_images.append(media_rel(f"{stem}.jpg"))
            img_i += 1
            out["images_added"] += 1
            continue
        fn = _download_image(url, media_dir, stem)
        if fn:
            rel = media_rel(fn)
            if rel not in local_images:
                local_images.append(rel)
                out["images_added"] += 1
                img_i += 1

    vid_i = len(local_videos)
    for url in remote_videos:
        if len(local_videos) >= MAX_VIDEOS:
            break
        if url.endswith(".m3u8") or url.endswith(".mpd"):
            continue
        uk = _url_key(url)
        if uk in seen_url:
            continue
        seen_url.add(uk)
        stem = f"trailer_{vid_i + 1:02d}"
        if dry_run:
            local_videos.append(media_rel(f"{stem}.mp4"))
            vid_i += 1
            out["videos_added"] += 1
            continue
        fn = _download_video(url, media_dir, stem)
        if fn:
            rel = media_rel(fn)
            if rel not in local_videos:
                local_videos.append(rel)
                out["videos_added"] += 1
                vid_i += 1

    if len(local_videos) < TARGET_VIDEOS and not dry_run:
        for movie in fetch_steam_movies(doc, _get_json):
            if len(local_videos) >= MAX_VIDEOS:
                break
            stem = f"trailer_{len(local_videos) + 1:02d}"
            fn = _download_dash_movie(movie, media_dir, stem)
            if fn:
                rel = media_rel(fn)
                if rel not in local_videos:
                    local_videos.append(rel)
                    out["videos_added"] += 1
            thumb = movie.get("thumbnail")
            if isinstance(thumb, str) and thumb.startswith("http") and len(local_images) < img_cap:
                tfn = _download_image(thumb, media_dir, f"image_{len(local_images) + 1:02d}")
                if tfn:
                    rel = media_rel(tfn)
                    if rel not in local_images:
                        local_images.append(rel)
                        out["images_added"] += 1

    if dry_run:
        return out

    doc["images"] = local_images[:MAX_IMAGES]
    if local_videos:
        doc["videos"] = local_videos[:MAX_VIDEOS]
    elif "videos" in doc and not local_videos:
        doc.pop("videos", None)
    yo = doc.setdefault("yandex_offer", {})
    if isinstance(yo, dict):
        yo["pictures"] = list(doc["images"])
    doc["media_enriched_at"] = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    apply_media_paths_to_doc(doc)
    (product_dir / "product.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _update_franchise_cache(product_dir, doc)
    return out


def rewrite_keep_local(paths: object, product_dir: Path) -> list[str]:
    if not isinstance(paths, list):
        return []
    out: list[str] = []
    for p in paths:
        if not isinstance(p, str):
            continue
        p = p.strip()
        if p.startswith(LEGACY_PREFIX):
            p = MEDIA_PREFIX + p[len(LEGACY_PREFIX) :]
        if not p.startswith(MEDIA_PREFIX):
            continue
        if (product_dir / p.replace("/", os.sep)).is_file():
            out.append(p)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich catalog product media")
    parser.add_argument("--apply", action="store_true", help="Write files and JSON (default: dry-run)")
    parser.add_argument("--limit", type=int, default=None, help="Process at most N products")
    parser.add_argument(
        "--skip-if-exists",
        action="store_true",
        help="Skip when media/ exists and JSON already references media/",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip unique_keys listed in state/data/media_enrich_resume.json",
    )
    parser.add_argument("--reset-resume", action="store_true", help="Clear resume file before run")
    parser.add_argument(
        "--skip-if-sufficient",
        action="store_true",
        help=f"Skip when product already has >={MIN_TOTAL_MEDIA} media and >={MIN_VIDEOS} video(s)",
    )
    parser.add_argument(
        "--web-search",
        action="store_true",
        help="Use Bing/DDG/Pinterest-style search when listing sources are thin",
    )
    parser.add_argument("--worker-id", type=int, default=None, help="Worker shard id (0..workers-1)")
    parser.add_argument("--workers", type=int, default=1, help="Total parallel worker shards")
    parser.add_argument(
        "--product-key",
        default=None,
        help="Only enrich this catalog unique_key (smoke test)",
    )
    parser.add_argument(
        "--eneba-only",
        action="store_true",
        help="Only products linked to eneba.com (purchase_links, eneba_url, source_url)",
    )
    parser.add_argument(
        "--missing-media-first",
        action="store_true",
        help="Process rows missing media quota before ones that already qualify",
    )
    parser.add_argument(
        "--skip-stub-listings",
        action="store_true",
        help="Skip Wildberries placeholder rows (wildberriesdetailaspx in unique_key / shopSku)",
    )
    args = parser.parse_args()
    _lower_windows_priority()
    dry_run = not args.apply
    skip_if_exists = args.skip_if_exists or os.environ.get("MEDIA_SKIP_IF_EXISTS", "").strip() in (
        "1",
        "true",
        "yes",
    )
    skip_if_sufficient = args.skip_if_sufficient or os.environ.get(
        "MEDIA_SKIP_IF_SUFFICIENT", ""
    ).strip() in ("1", "true", "yes")
    web_search = args.web_search or os.environ.get("MEDIA_ENRICH_WEB_SEARCH", "").strip() in (
        "1",
        "true",
        "yes",
    )
    worker_id = args.worker_id
    if worker_id is None and os.environ.get("MEDIA_ENRICH_WORKER_ID", "").strip().isdigit():
        worker_id = int(os.environ["MEDIA_ENRICH_WORKER_ID"])
    worker_count = args.workers
    if worker_count <= 0:
        worker_count = 1
    ensure_layout()

    resume_file = _resume_path(worker_id)
    state = {"done_keys": [], "stats": {}}
    if args.reset_resume and resume_file.is_file():
        resume_file.unlink()
    if args.resume:
        state = _load_resume(resume_file)
    done = set(state.get("done_keys") or [])
    done |= _load_merged_done_keys()

    files = sorted(iter_product_json_files())
    if args.eneba_only:
        filtered: list[Path] = []
        for pf in files:
            try:
                d = json.loads(pf.read_text(encoding="utf-8"))
            except Exception:
                continue
            if has_eneba_link(d):
                filtered.append(pf)
        files = filtered
    if args.skip_stub_listings:
        filtered_stubs: list[Path] = []
        for pf in files:
            try:
                d = json.loads(pf.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not is_wildberries_stub_listing(d):
                filtered_stubs.append(pf)
        files = filtered_stubs
    if args.missing_media_first and not args.product_key:
        def _sort_key(pf: Path) -> tuple[int, str]:
            try:
                d = json.loads(pf.read_text(encoding="utf-8"))
            except Exception:
                return (1, str(pf))
            need = 0 if media_quota_met(pf.parent, d) else 1
            return (-need, d.get("unique_key") or str(pf))

        files = sorted(files, key=_sort_key)
    if args.product_key:
        matched: list[Path] = []
        for pf in files:
            try:
                d = json.loads(pf.read_text(encoding="utf-8"))
                if d.get("unique_key") == args.product_key:
                    matched.append(pf)
            except Exception:
                continue
        files = matched
    shard_total = int(os.environ.get("MEDIA_ENRICH_SHARD_TOTAL", "0") or "0")
    shard_id = os.environ.get("MEDIA_ENRICH_SHARD_ID", "")
    shard = f" worker={worker_id}/{worker_count}" if worker_id is not None else ""
    if shard_total > 1:
        shard += f" global_shard={shard_id or worker_id}/{shard_total}"
    print(
        f"media_enrich: catalog_files={len(files)} dry_run={dry_run}{shard} "
        f"merged_done={len(done)}",
        flush=True,
    )
    totals = {
        "processed": 0,
        "skipped": 0,
        "images_added": 0,
        "videos_added": 0,
        "errors": 0,
    }

    for i, pf in enumerate(files):
        if args.limit is not None and totals["processed"] >= args.limit:
            break
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            totals["errors"] += 1
            continue
        key = doc.get("unique_key") or str(pf)
        if args.product_key and key != args.product_key:
            continue
        if worker_id is not None and not args.product_key and not _key_owned_by_worker(
            key, worker_id, worker_count
        ):
            continue
        if args.resume and key in done:
            continue
        totals["processed"] += 1
        product_dir = pf.parent
        try:
            stats = enrich_one(
                product_dir,
                doc,
                dry_run=dry_run,
                skip_if_exists=skip_if_exists,
                skip_if_sufficient=skip_if_sufficient,
                web_search=web_search,
            )
        except Exception:
            totals["errors"] += 1
            continue
        totals["skipped"] += stats.get("skipped", 0)
        totals["images_added"] += stats.get("images_added", 0)
        totals["videos_added"] += stats.get("videos_added", 0)
        quota_now = media_quota_met(product_dir, doc)
        line = (
            f"media_enrich: key={key} skipped={stats.get('skipped', 0)} "
            f"images_added={stats.get('images_added', 0)} "
            f"videos_added={stats.get('videos_added', 0)} quota_met={quota_now}"
        )
        print(line, flush=True)
        _append_enrich_log(line)
        if args.apply and args.resume and quota_now:
            done.add(key)
            state["done_keys"] = sorted(done)
            _save_resume(resume_file, state)
        if totals["processed"] % 25 == 0:
            done |= _load_merged_done_keys()
            print(
                f"media_enrich: checkpoint processed={totals['processed']} "
                f"skipped={totals['skipped']} images_added={totals['images_added']} "
                f"videos_added={totals['videos_added']} errors={totals['errors']} "
                f"resume_done={len(done)}",
                flush=True,
            )

    print(
        f"media_enrich: files={len(files)} processed={totals['processed']} "
        f"skipped={totals['skipped']} images_added={totals['images_added']} "
        f"videos_added={totals['videos_added']} errors={totals['errors']} apply={args.apply}"
    )


if __name__ == "__main__":
    main()