import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://www.k4g.com/", virtual_time_ms=20000, timeout=60)
print("len", len(h))
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\k4g_home.html", "w", encoding="utf-8").write(h)
# search form + api
for pat in [r'<form[^>]*action="([^"]*)"', r'/search[a-z0-9./_-]*', r'/api/[a-z0-9./_-]+', r'graphql', r'elastic[a-z0-9./_-]*', r'k4g[a-z0-9./_-]*api[a-z0-9./_-]*']:
    hits = list(dict.fromkeys(re.findall(pat, h, re.I)))
    if hits:
        print(pat, "->", hits[:8])
