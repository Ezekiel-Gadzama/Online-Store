import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://www.g2a.com/search?query=GTA+V", virtual_time_ms=16000, timeout=50)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\g2a_sample.html", "w", encoding="utf-8").write(h)
print("len", len(h))
# product links + names + prices
for m in re.finditer(r'href="(https://www\.g2a\.com/[a-z0-9\-/]+)"[^>]*>', h):
    u = m.group(1)
    if '/search' in u or '/category' in u or u.endswith('.com/'):
        continue
    print("LINK:", u[:90])
# name + price patterns
i = h.find("Grand Theft Auto")
if i >= 0:
    print("\nGTA context:", re.sub(r"\s+", " ", h[i-100:i+400])[:450])
# json-ld
for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
    print("JSONLD:", m.group(1)[:250])
