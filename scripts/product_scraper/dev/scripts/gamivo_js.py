import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_sample.html", encoding="utf-8").read()
bundles = set(re.findall(r'src="([^"]+\.js)"', h))
print("js bundles:", len(bundles))
found = {}
for b in sorted(bundles):
    url = "https://www.gamivo.com" + b if b.startswith("/") else b
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        data = r.read().decode("utf-8", "ignore")
    except Exception:
        continue
    for pat in [r'graphql[a-z0-9./_-]*', r'/api/[a-z0-9./_-]+', r'products?/search[a-z0-9./_-]*', r'suggestion[a-z0-9./_-]*', r'search[a-z0-9./_-]*api[a-z0-9./_-]*']:
        for m in re.finditer(pat, data, re.I):
            found.setdefault(m.group(0), b)
print("\nAPI candidates:")
for k, v in list(found.items())[:25]:
    print(f"  {k}  ({v.split('/')[-1][:28]})")
