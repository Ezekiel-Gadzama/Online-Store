import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch("https://www.offgamers.com/search?q=steam", virtual_time_ms=40000, timeout=120)
print("len", len(h))
print("json url", re.findall(r'"url"\s*:\s*"(https://www\.offgamers\.com[^"]+)"', h)[:5])
print("rel pid", re.findall(r'href="(/[a-z]{2}/[a-z0-9\-/]+)"', h)[:8])