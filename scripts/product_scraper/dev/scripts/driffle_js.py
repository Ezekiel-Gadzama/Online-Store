import re, io, sys, urllib.request, ssl, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}

h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\driffle_headless.html", encoding="utf-8").read()
# find JS bundle urls
bundles = set(re.findall(r'src="(/_next/static/[^"]+\.js)"', h)) | set(re.findall(r'src="(https://[^"]+\.js)"', h))
print("bundles found:", len(bundles))
for b in sorted(bundles)[:20]:
    print("  ", b)

# also check __NEXT_DATA__ buildId for the chunk path
m = re.search(r'"buildId":"([^"]+)"', h)
print("buildId:", m.group(1) if m else None)

# download each bundle and grep for api.driffle.com usage
found = {}
for b in sorted(bundles):
    url = "https://www.driffle.com" + b if b.startswith("/") else b
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=30, context=ctx)
        data = r.read().decode("utf-8", "ignore")
    except Exception as e:
        continue
    for m2 in re.finditer(r'api\.driffle\.com[^"\']*', data):
        found.setdefault(m2.group(0), b)
    for m2 in re.finditer(r'["\'](/[a-z0-9/_-]*(?:products?|search|catalog)[a-z0-9/_-]*)["\']', data, re.I):
        found.setdefault(m2.group(1), b)

print("\nAPI/endpoint candidates:")
for k, v in list(found.items())[:30]:
    print(f"  {k}  (from {v.split('/')[-1][:30]})")
