"""Web image/video search helpers for catalog media enrichment (rate-limited)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
from typing import Any, Callable

import scraper
from catalog_media import steam_app_ids_from_text, steam_media_urls

_BING_MURL_RE = re.compile(r'murl&quot;:&quot;(https?://[^&]+?)&quot;')
_BING_MURL_JSON_RE = re.compile(r'"murl":"(https?://[^"]+)"')
_VQD_RE = re.compile(r"vqd[=:\"']+([\w-]+)")

_sleep_s = float(os.environ.get("MEDIA_ENRICH_SLEEP", "2.5"))
_last_request_at = 0.0

_EDITION_TAIL = re.compile(
    r"\b(steam\s*key|cd\s*key|global|eu|pc|xbox|playstation|ps\d|switch|"
    r"standard|deluxe|ultimate|gold|premium|edition|pre[- ]?order)\b",
    re.I,
)


def throttle() -> None:
    global _last_request_at
    gap = _sleep_s - (time.time() - _last_request_at)
    if gap > 0:
        time.sleep(gap)
    _last_request_at = time.time()


def clean_search_title(doc: dict[str, Any]) -> str:
    for key in ("game", "series", "name"):
        raw = doc.get(key)
        if isinstance(raw, str) and raw.strip():
            title = raw.strip()
            break
    else:
        title = "game"
    title = _EDITION_TAIL.sub(" ", title)
    title = re.sub(r"\s+", " ", title).strip()
    return title[:120] or "game"


def franchise_slug(doc: dict[str, Any]) -> str:
    base = clean_search_title(doc)
    norm = re.sub(r"[^a-z0-9]+", "", base.lower())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def search_queries(doc: dict[str, Any]) -> list[str]:
    title = clean_search_title(doc)
    platform = (doc.get("platform") or "").strip()
    out = [
        f"{title} game screenshot",
        f"{title} {platform} art".strip(),
        f"{title} steam",
    ]
    seen: set[str] = set()
    unique: list[str] = []
    for q in out:
        qn = re.sub(r"\s+", " ", q).strip()
        if qn.lower() not in seen:
            seen.add(qn.lower())
            unique.append(qn)
    return unique


def bing_image_search(query: str, *, max_results: int = 12) -> list[str]:
    throttle()
    url = "https://www.bing.com/images/search?q=" + urllib.parse.quote(query) + "&form=HDRSC2&first=1"
    try:
        html = scraper.http_get(url, timeout=35).decode("utf-8", "ignore")
    except Exception:
        return []
    urls: list[str] = []
    for rx in (_BING_MURL_RE, _BING_MURL_JSON_RE):
        for m in rx.finditer(html):
            u = m.group(1).replace("&amp;", "&")
            if u not in urls:
                urls.append(u)
            if len(urls) >= max_results:
                return urls
    return urls


def ddg_image_search(query: str, *, max_results: int = 12) -> list[str]:
    throttle()
    landing = "https://duckduckgo.com/?q=" + urllib.parse.quote(query) + "&iax=images&ia=images"
    try:
        html = scraper.http_get(landing, timeout=35).decode("utf-8", "ignore")
    except Exception:
        return []
    m = _VQD_RE.search(html)
    if not m:
        return []
    vqd = m.group(1)
    api = (
        "https://duckduckgo.com/i.js?"
        + urllib.parse.urlencode(
            {"l": "us-en", "o": "json", "q": query, "vqd": vqd, "f": ",,,,", "p": "1"}
        )
    )
    throttle()
    try:
        payload = json.loads(
            scraper.http_get(api, timeout=35, headers={"Referer": landing}).decode("utf-8", "ignore")
        )
    except Exception:
        return []
    out: list[str] = []
    for row in payload.get("results") or []:
        u = row.get("image")
        if isinstance(u, str) and u.startswith("http") and u not in out:
            out.append(u)
        if len(out) >= max_results:
            break
    return out


def pinterest_via_bing(query: str, *, max_results: int = 8) -> list[str]:
    return bing_image_search(f"site:pinterest.com {query}", max_results=max_results)


def collect_web_images(doc: dict[str, Any], *, max_per_query: int = 10) -> list[str]:
    urls: list[str] = []
    for q in search_queries(doc):
        for batch in (
            bing_image_search(q, max_results=max_per_query),
            ddg_image_search(q, max_results=max_per_query),
            pinterest_via_bing(q, max_results=max(4, max_per_query // 2)),
        ):
            for u in batch:
                if u not in urls:
                    urls.append(u)
        if len(urls) >= max_per_query * 3:
            break
    return urls


def steam_search_app_media(
    doc: dict[str, Any],
    *,
    get_json: Callable,
    steam_search: Callable[[str], list[dict]],
) -> tuple[list[str], list[str]]:
    """Steam storesearch + API media for name matches."""
    images: list[str] = []
    videos: list[str] = []
    title = clean_search_title(doc)

    def extend(si: list[str], sv: list[str]) -> None:
        for u in si:
            if u not in images:
                images.append(u)
        for u in sv:
            if u not in videos:
                videos.append(u)

    for appid in steam_app_ids_from_text(
        doc.get("source_url"),
        doc.get("eneba_url"),
        json.dumps(doc.get("purchase_links") or [])[:4000],
    ):
        extend(*steam_media_urls(appid, get_json))

    try:
        hits = steam_search(title) or []
    except Exception:
        hits = []
    for row in hits[:2]:
        url = row.get("url") or ""
        if "/app/" not in url:
            continue
        try:
            appid = int(url.rstrip("/").split("/app/")[-1].split("?")[0])
        except ValueError:
            continue
        extend(*steam_media_urls(appid, get_json))
    return images, videos


def steam_movie_dash_base(movie: dict[str, Any]) -> str | None:
    """Directory URL for DASH segments (init + chunks) from a Steam ``movies[]`` row."""
    for key in ("dash_h264", "dash_av1"):
        raw = movie.get(key)
        if not isinstance(raw, str) or not raw.startswith("http"):
            continue
        path = raw.split("?", 1)[0]
        if path.endswith(".mpd"):
            return path[: -len(".mpd")] + "/"
    return None


def download_steam_dash_preview(
    movie: dict[str, Any],
    *,
    stream_idx: int | None = None,
    max_chunks: int | None = None,
) -> bytes | None:
    """Concat init + first media segments into one blob (short preview clip)."""
    base = steam_movie_dash_base(movie)
    if not base:
        return None
    chunks = max_chunks
    if chunks is None:
        chunks = int(os.environ.get("MEDIA_ENRICH_HLS_CHUNKS", "4"))
    chunks = max(1, min(chunks, 12))
    indices = [stream_idx] if stream_idx is not None else (0, 1, 2, 3)
    for idx in indices:
        if idx is None:
            continue
        init_name = f"init-stream{idx}.m4s"
        buf = bytearray()
        try:
            buf.extend(scraper.http_get(base + init_name, timeout=60))
        except Exception:
            continue
        for i in range(1, chunks + 1):
            if i > 1:
                throttle()
            try:
                buf.extend(
                    scraper.http_get(base + f"chunk-stream{idx}-{i:05d}.m4s", timeout=90)
                )
            except Exception:
                break
        if len(buf) >= 20_000:
            return bytes(buf)
    return None


def steam_movie_thumbnails(movies: list[dict]) -> list[str]:
    out: list[str] = []
    for mv in movies:
        thumb = mv.get("thumbnail")
        if isinstance(thumb, str) and thumb.startswith("http") and thumb not in out:
            out.append(thumb)
    return out


def fetch_steam_movies(doc: dict[str, Any], get_json: Callable) -> list[dict[str, Any]]:
    appids = steam_app_ids_from_text(
        doc.get("source_url"),
        doc.get("eneba_url"),
        json.dumps(doc.get("purchase_links") or [])[:4000],
    )
    title = clean_search_title(doc)
    if not appids:
        try:
            import crossref

            for row in (crossref.steam_search(title) or [])[:1]:
                url = row.get("url") or ""
                if "/app/" in url:
                    appids.append(int(url.split("/app/")[-1].split("?")[0]))
        except Exception:
            pass
    movies: list[dict] = []
    for appid in appids[:2]:
        try:
            j = get_json(
                f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=us&l=en",
                timeout=45,
            )
            block = j.get(str(appid)) or {}
            if not block.get("success"):
                continue
            for mv in block.get("data", {}).get("movies") or []:
                if isinstance(mv, dict):
                    movies.append(mv)
        except Exception:
            continue
    return movies