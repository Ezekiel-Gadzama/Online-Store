import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch
h = chrome_fetch("https://www.offgamers.com/game-cards", virtual_time_ms=35000, timeout=120)
print("len", len(h))
print("sample", re.findall(r'href="(https://www\.offgamers\.com/[^"]+)"', h)[:8])
print("rel", re.findall(r'href="(/[a-z]{2}/[a-z0-9\-/]+)"', h)[:8])