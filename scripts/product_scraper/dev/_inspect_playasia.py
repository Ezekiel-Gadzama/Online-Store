import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

h = chrome_fetch(
    "https://www.play-asia.com/search/digital/30/1",
    virtual_time_ms=90000,
    timeout=150,
)
print("len", len(h))
for pat in [
    r'href="(https://www\.play-asia\.com/en/[^"]+/\d{2}/[a-z0-9]+)"',
    r'href="(/en/[^"]+/\d{2}/[a-z0-9]+)"',
    r'href="(https://www\.play-asia\.com/[^"]+/\d{2}/[a-z0-9]+)"',
]:
    m = re.findall(pat, h or "", re.I)
    print(len(m), m[:5])