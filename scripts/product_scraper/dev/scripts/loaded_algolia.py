import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://loaded.com/search?q=GTA+V", virtual_time_ms=20000, timeout=60)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\loaded_search.html", "w", encoding="utf-8").write(h)
# algolia config: appId + apiKey + indexName
for pat in [r'algoliasearch\s*\(\s*["\']([A-Z0-9]{10})["\']\s*,\s*["\']([a-f0-9]{32})["\']',
            r'indexName["\']?\s*[:=]\s*["\']([^"\']+)',
            r'"appId"\s*:\s*"([A-Z0-9]{10})"',
            r'"apiKey"\s*:\s*"([a-f0-9]{32})"',
            r'applicationID["\']?\s*[:=]\s*["\']([A-Z0-9]{10})']:
    hits = list(dict.fromkeys(re.findall(pat, h)))
    if hits:
        print(pat[:40], "->", hits[:6])
# find algolia context
i = h.lower().find("algolia")
if i >= 0:
    print("\nctx:", re.sub(r"\s+", " ", h[max(0,i-80):i+260])[:300])
