"""Probe one URL: print blocked flag, title, extracted link count."""
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harvest.shop_enumerate import _extract_site_links, _html_looks_blocked
from headless import chrome_fetch

sid = sys.argv[1]
url = sys.argv[2]
h = chrome_fetch(url, virtual_time_ms=int(__import__("os").environ.get("CHROME_ENUM_VIRTUAL_MS", "70000")), timeout=150)
blocked = _html_looks_blocked(h)
ti = re.search(r"<title[^>]*>([^<]+)", h or "", re.I)
base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
links = _extract_site_links(sid, h, base) if not blocked else []
print(f"sid={sid} blocked={blocked} len={len(h or '')} links={len(links)} title={(ti.group(1) if ti else '')[:70]!r}")
print("url", url)
for u, _ in links[:5]:
    print(" ", u)