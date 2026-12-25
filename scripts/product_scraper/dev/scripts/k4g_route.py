import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
base = "https://www.k4g.com/_next/static/chunks/"
chunks = ["pages/index-41928fc144030f17.js", "56360.7bb249e9f0df67bd.js", "11526-270a0427aa969459.js"]
for c in chunks:
    try:
        req = urllib.request.Request(base + c, headers=UA)
        data = urllib.request.urlopen(req, timeout=25, context=ctx).read().decode("utf-8", "ignore")
    except Exception:
        continue
    # find search route/navigation patterns
    for m in re.finditer(r'["\'](/search[a-z0-9./_-]*|/catalog[a-z0-9./_-]*|/store[a-z0-9./_-]*|/products[a-z0-9./_-]*)["\']', data):
        print(f"[{c[:22]}] route:", m.group(1))
    for m in re.finditer(r'(searchQuery|searchPhrase|searchInput|onSearch|handleSearch)', data):
        s = max(0, m.start()-60)
        print(f"[{c[:22]}] {m.group(1)}: ...{data[s:m.end()+80]}...".replace("\n", " ")[:160])
