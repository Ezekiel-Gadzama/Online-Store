import urllib.request, ssl, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
base = "https://assets.driffle.com/_next/static/chunks/"
chunks = ["7896-0a79aab7a15f13f2.js", "14664-44295cef0127894f.js", "47525-57a6e6246d422625.js"]
out = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
for c in chunks:
    try:
        req = urllib.request.Request(base + c, headers=UA)
        r = urllib.request.urlopen(req, timeout=30, context=ctx)
        data = r.read().decode("utf-8", "ignore")
        open(out + "\\" + c, "w", encoding="utf-8").write(data)
        print(f"=== {c} len={len(data)} ===")
        for pat in ["recommend/search", "catalog/v2", "api.driffle.com", "products?", "search?"]:
            for m in re.finditer(re.escape(pat), data):
                s = max(0, m.start()-120)
                print(f"  [{pat}] ...{data[s:m.end()+160]}...".replace("\n", " "))
                break  # first occurrence only
    except Exception as e:
        print(c, "ERR", e)
