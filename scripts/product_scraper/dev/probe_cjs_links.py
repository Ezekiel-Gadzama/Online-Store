import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch(
    "https://www.cjs-cdkeys.com/categories/All-Products?sort=newest",
    virtual_time_ms=50000,
    timeout=150,
)
print("len", len(h))
patterns = [
    r'href="(/[a-z0-9\-/]*(?:steam|key|game)[a-z0-9\-/]*)"',
    r'href="(https://www\.cjs-cdkeys\.com/products/[^"]+)"',
    r'href="(https://www\.cjs-cdkeys\.com/p/[^"]+)"',
    r'data-url="([^"]+)"',
    r'"/product/',
]
for pat in patterns:
    m = re.findall(pat, h, re.I)
    print(pat[:55], len(m), m[:3])