"""Quick probe of shop listing HTML (run from product_scraper/)."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

url = sys.argv[1] if len(sys.argv) > 1 else "https://www.cdkeys.com/pc-games?sortBy=latest"
h = chrome_fetch(url, virtual_time_ms=30000, timeout=90)
print("len", len(h))
if h.startswith("__ERR"):
    print(h)
    sys.exit(1)
print("title", re.search(r"<title[^>]*>([^<]+)", h, re.I))
for pat in (
    r'href="(https://www\.instant-gaming\.com/en/[^"]+)"',
    r'href="(/[a-z]{2}/[0-9]+-[^"]+)"',
    r'data-url="([^"]+)"',
    r'class="[^"]*item[^"]*game',
):
    m = re.findall(pat, h[:500000])
    print(pat[:40], "count", len(m), "sample", m[:3])