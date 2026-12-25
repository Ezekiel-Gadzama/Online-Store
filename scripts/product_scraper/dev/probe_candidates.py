"""Probe candidate listing URLs (temporary dev helper)."""
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harvest.shop_enumerate import _extract_site_links, _html_looks_blocked
from headless import chrome_fetch

CANDIDATES = {
    "startselect": [
        "https://www.startselect.com/gb-en",
        "https://www.startselect.com/gb-en/gaming",
        "https://www.startselect.com/gb-en/pc-games",
        "https://www.startselect.com/gb-en/pre-orders",
        "https://startselect.com/gb-en",
    ],
    "cdkeys": [
        "https://www.cjs-cdkeys.com/categories/All-Products?sort=newest",
        "https://www.cdkeys.com/pc-games",
        "https://www.cdkeys.com/catalogsearch/result/?q=steam",
    ],
    "instant_gaming": [
        "https://www.instant-gaming.com/en/search/?sort_by=release_date_dt",
    ],
    "mmoga": [
        "https://www.mmoga.com/Steam-Games/",
        "https://www.mmoga.com/Steam-Games/2/",
    ],
    "seagm": [
        "https://www.seagm.com/en-gb/cd-key",
        "https://www.seagm.com/cd-key",
        "https://www.seagm.com/en-us/cd-key",
    ],
    "offgamers": [
        "https://www.offgamers.com/gb/game-cards",
        "https://www.offgamers.com/gb/catalog",
        "https://www.offgamers.com/gb/game-cards/steam",
    ],
    "hrk": [
        "https://www.hrkgame.com/products/trending",
        "https://www.hrkgame.com/en/products/trending",
        "https://www.hrkgame.com/en/products/new",
    ],
    "difmark": [
        "https://difmark.com/digital/cd-keys",
        "https://difmark.com/en/digital/cd-keys",
        "https://difmark.com/cd-keys",
    ],
    "playasia": [
        "https://www.play-asia.com/search/digital/30/1",
        "https://www.play-asia.com/search/digital",
    ],
    "recharge": [
        "https://www.recharge.com/en/gb/gaming",
        "https://www.recharge.com/en/gb",
    ],
    "nuuvem": [
        "https://www.nuuvem.com/en/catalog/all",
        "https://www.nuuvem.com/br-en/catalog/all",
    ],
}


def base_of(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def main() -> None:
    for sid, urls in CANDIDATES.items():
        print(f"=== {sid} ===")
        for u in urls:
            h = chrome_fetch(u, virtual_time_ms=45000, timeout=120)
            blocked = _html_looks_blocked(h)
            ti = re.search(r"<title[^>]*>([^<]+)", h or "", re.I)
            title = (ti.group(1) if ti else "")[:60]
            links = _extract_site_links(sid, h, base_of(u)) if not blocked else []
            print(
                f"  blocked={blocked} links={len(links)} len={len(h or '')} "
                f"title={title!r}\n    url={u}"
            )
            if links[:2]:
                print(f"    sample={links[:2]}")


if __name__ == "__main__":
    main()