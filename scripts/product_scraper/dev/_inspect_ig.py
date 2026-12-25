import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch(
    "https://www.instant-gaming.com/en/search/?sort_by=release_date_dt",
    virtual_time_ms=35000,
    timeout=90,
)
t = re.search(r"<title[^>]*>([^<]+)", h or "", re.I)
print("title", (t.group(1) if t else "")[:80])
print("cf", "just a moment" in (h or "").lower())
print("len", len(h or ""))
print("ig_buy", len(re.findall(r'href="(/en/\d+-[^"]+)"', h or "")))
print("any_buy", len(re.findall(r"-buy-", h or "")))
samples = re.findall(r'href="(https://www\.instant-gaming\.com/[^"]+)"', h or "")[:8]
print("samples", samples)