import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch("https://www.recharge.com/en/gb/gaming", virtual_time_ms=90000, timeout=150)
print("len", len(h))
for pat in [
    r'href="(https://www\.recharge\.com/en/gb/[^"]+)"',
    r'"url"\s*:\s*"(https://www\.recharge\.com[^"]+)"',
    r'data-testid="product-card"[^>]*href="([^"]+)"',
]:
    m = re.findall(pat, h or "", re.I)
    print(len(m), m[:8])