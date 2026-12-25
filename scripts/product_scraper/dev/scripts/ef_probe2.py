import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://www.electronicfirst.com/", virtual_time_ms=20000, timeout=60)
print("len", len(h))
# search form/route/api
for pat in [r'<form[^>]*action="([^"]*)"', r'/search[a-z0-9./_-]*', r'/api/[a-z0-9./_-]+', r'graphql', r'algolia', r'"query"', r'__NEXT_DATA__', r'__NUXT__', r'nuxt']:
    hits = list(dict.fromkeys(re.findall(pat, h, re.I)))[:6]
    if hits:
        print(pat, "->", hits)
