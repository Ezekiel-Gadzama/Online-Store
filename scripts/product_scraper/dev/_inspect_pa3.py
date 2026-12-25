import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

for url in (
    "https://www.play-asia.com/search/preorder/30/1",
    "https://www.play-asia.com/search/PC%20download/30/1",
):
    h = chrome_fetch(url, virtual_time_ms=90000, timeout=150)
    a = re.findall(r'href="(/en/[^"]+/13/[a-z0-9]+)"', h or "")
    print(url, "13count", len(set(a)), list(dict.fromkeys(a))[:4])