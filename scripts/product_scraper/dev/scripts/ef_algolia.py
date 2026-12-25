import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://www.electronicfirst.com/", virtual_time_ms=20000, timeout=60)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ef_home.html", "w", encoding="utf-8").write(h)
# find algolia config
for pat in [r'algolia[a-z0-9./_\-]*', r'[A-Z0-9]{10}', r'[a-f0-9]{32}', r'indexName["\']?\s*[:=]\s*["\']([^"\']+)', r'applicationID["\']?\s*[:=]\s*["\']([A-Z0-9]+)']:
    hits = list(dict.fromkeys(re.findall(pat, h)))
    if hits:
        print(pat, "->", hits[:8])
# find algolia context
i = h.lower().find("algolia")
if i >= 0:
    print("\nALGOLIA ctx:", re.sub(r"\s+", " ", h[max(0,i-100):i+300])[:350])
