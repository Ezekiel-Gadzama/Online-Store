import urllib.request, ssl, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
base = "https://static.eneba.games/"
bundles = [
    "main.b2d0b57784588db5395f.bundle.js",
    "containers-ProductEntryPage.dc9694419c59eec2bd22.part.js",
    "data.03a749892bd36782cd58.bundle.js",
    "search.a2f21f03ebe3c174ae20.bundle.js",
]
out = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
for b in bundles:
    url = base + b
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=40, context=ctx)
        data = r.read().decode("utf-8", "ignore")
        fn = out + "\\" + b.split(".")[0] + ".js"
        open(fn, "w", encoding="utf-8").write(data)
        print(f"{b}: {len(data)} bytes")
        # search for graphql endpoints
        for pat in ["graphql", "auctions", "auction", "apollo", "uri:", "endpoint", "https://www.eneba.com/"]:
            hits = len(re.findall(re.escape(pat), data, re.I))
            if hits:
                print(f"    {pat!r}: {hits}")
    except Exception as e:
        print(f"{b}: ERR {e}")
