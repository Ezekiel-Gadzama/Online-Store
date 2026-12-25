import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch("https://www.play-asia.com/search/preorder/30/1", virtual_time_ms=90000, timeout=150)
for pat in [
    r"/13/[a-z0-9]{4,8}",
    r"70g[a-z0-9]{3}",
    r'"canonical_url"\s*:\s*"([^"]+)"',
    r'"product_id"',
]:
    m = re.findall(pat, h or "", re.I)
    print(pat, len(m), m[:5])