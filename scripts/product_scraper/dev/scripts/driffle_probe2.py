import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch
import urllib.parse

q = urllib.parse.quote("GTA V")
h = chrome_fetch(f"https://www.driffle.com/search?q={q}", virtual_time_ms=10000, timeout=45)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\driffle_headless.html", "w", encoding="utf-8").write(h)
print("len", len(h))
# find __NEXT_DATA__ products
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
if m:
    j = json.loads(m.group(1))
    # search for product entries
    s = json.dumps(j, ensure_ascii=False)
    # find product names + prices in the redux lister
    print("has 'lister':", "lister" in s, "| has 'products':", "products" in s)
    # dump the lister.products if present
    rp = j.get("props", {}).get("pageProps", {}).get("reduxInitialState", {})
    lister = rp.get("lister", {})
    prods = lister.get("products") or lister.get("items") or lister.get("results")
    print("lister keys:", list(lister.keys())[:20])
    print("products type:", type(prods).__name__, "count:", len(prods) if prods else 0)
    if prods:
        for p in prods[:5]:
            print(json.dumps(p, ensure_ascii=False)[:300])
