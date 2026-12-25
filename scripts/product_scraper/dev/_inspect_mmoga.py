import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch("https://www.mmoga.com/Steam-Games/", virtual_time_ms=70000, timeout=150)
print("len", len(h))
pats = [
    r'href="(https://www\.mmoga\.com/[^"]+\.html)"',
    r'href="(/Steam-Games/[^"]+\.html)"',
    r'data-href="([^"]+)"',
]
for pat in pats:
    m = re.findall(pat, h or "", re.I)
    print(pat[:50], len(m), m[:5])