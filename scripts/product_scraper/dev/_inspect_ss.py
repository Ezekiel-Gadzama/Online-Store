import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from headless import chrome_fetch

url = sys.argv[1] if len(sys.argv) > 1 else "https://startselect.com/gb-en/gift-cards"
h = chrome_fetch(url, virtual_time_ms=70000, timeout=150)
prods = re.findall(r'href="(https://startselect\.com/gb-en/[a-z0-9\-]+/\d+)"', h or "", re.I)
print("url", url, "prods", len(set(prods)), list(dict.fromkeys(prods))[:10])
pages = re.findall(r'href="(https://startselect\.com/gb-en/[a-z0-9\-/]+)"', h or "", re.I)
cats = [p for p in pages if p.count("/") <= 4 and not re.search(r"/\d+$", p)]
print("cats", list(dict.fromkeys(cats))[:12])