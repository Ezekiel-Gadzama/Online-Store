import urllib.request, ssl, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}

# download the index chunk + a few that had catalog/search references
base = "https://assets.driffle.com/_next/static/chunks/"
chunks = ["index-70f337031f5ace16.js", "69989.15c6e96b6595550d.js"]
out = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
for c in chunks:
    try:
        req = urllib.request.Request(base + c, headers=UA)
        r = urllib.request.urlopen(req, timeout=30, context=ctx)
        data = r.read().decode("utf-8", "ignore")
        open(out + "\\" + c, "w", encoding="utf-8").write(data)
        print(f"=== {c} len={len(data)} ===")
        for pat in ["catalog/v2", "products", "searchQuery", "search?", "public/catalog"]:
            for m in re.finditer(re.escape(pat), data):
                s = max(0, m.start()-100)
                print(f"  [{pat}] ...{data[s:m.end()+140]}...".replace("\n", " "))
                break
    except Exception as e:
        print(c, "ERR", repr(e)[:100])
