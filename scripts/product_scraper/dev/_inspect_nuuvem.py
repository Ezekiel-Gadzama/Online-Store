import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

for url in (
    "https://www.nuuvem.com/en-us/catalog/all",
    "https://www.nuuvem.com/br-en/catalog/onsale",
    "https://www.nuuvem.com/en/catalog/all",
):
    h = chrome_fetch(url, virtual_time_ms=70000, timeout=150)
    t = re.search(r"<title[^>]*>([^<]+)", h or "", re.I)
    p = re.findall(r'href="(https://www\.nuuvem\.com/[^"]+/p/[^"]+)"', h or "")
    print(url, "title", (t.group(1) if t else "")[:50], "p_links", len(p), p[:2])