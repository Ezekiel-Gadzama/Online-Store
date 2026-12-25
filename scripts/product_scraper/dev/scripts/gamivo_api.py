import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_sample.html", encoding="utf-8").read()
for pat in [r'graphql', r'/api/[a-z0-9./_-]+', r'api\.gamivo[a-z0-9./_-]*', r'"https://[a-z0-9./_-]*gamivo[a-z0-9./_-]*api[a-z0-9./_-]*"', r'products/search[a-z0-9./_-]*', r'suggestion[a-z0-9./_-]*']:
    hits = list(dict.fromkeys(re.findall(pat, h, re.I)))
    if hits:
        print(f"{pat}: {hits[:8]}")
# find any embedded json with product data
for key in ["__NEXT_DATA__", "__NUXT__", "window.__", "initialState", "application/json"]:
    i = h.find(key)
    print(f"{key}: at {i}" if i >= 0 else f"{key}: not found")
