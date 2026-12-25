import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch("https://www.play-asia.com/search/digital/30/1", virtual_time_ms=90000, timeout=150)
a = re.findall(r'href="(/en/[^"]+\d{2}/[a-z0-9]+)"', h or "")
for mid in ("13", "12", "10", "11", "70"):
    subset = [x for x in a if f"/{mid}/" in x]
    print(mid, len(set(subset)), list(dict.fromkeys(subset))[:4])