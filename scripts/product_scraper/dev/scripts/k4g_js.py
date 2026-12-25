import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\k4g_home.html", encoding="utf-8").read()
bundles = set(re.findall(r'src="([^"]+\.js)"', h))
print("bundles:", len(bundles))
found = {}
for b in sorted(bundles):
    url = b if b.startswith("http") else ("https://www.k4g.com" + b if b.startswith("/") else b)
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        data = r.read().decode("utf-8", "ignore")
    except Exception:
        continue
    for pat in [r'graphql', r'/api/[a-z0-9./_-]+', r'search[a-z0-9./_-]*api[a-z0-9./_-]*', r'products?/search[a-z0-9./_-]*', r'elastic[a-z0-9./_-]*']:
        for m in re.finditer(pat, data, re.I):
            found.setdefault(m.group(0), b)
print("\nAPI candidates:")
for k, v in list(found.items())[:20]:
    print(f"  {k}  ({v.split('/')[-1][:26]})")
