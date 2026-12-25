import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

url = sys.argv[1] if len(sys.argv) > 1 else "https://www.instant-gaming.com/en/search/?sort_by=release_date_dt"
h = chrome_fetch(url, virtual_time_ms=int(__import__("os").environ.get("CHROME_ENUM_VIRTUAL_MS", "35000")), timeout=90)
print("len", len(h or ""))
if (h or "").startswith("__ERR"):
    print(h)
    raise SystemExit(1)
ig = re.findall(r'href="(/en/\d+-[^"]+)"', h)
print("ig_links", len(ig))