import urllib.request, ssl, json, io, sys, re, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def probe(name, url):
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:180]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:110]}")

q = urllib.parse.quote("Elden Ring")
probe("products", f"https://api.driffle.com/products?q={q}")
probe("v1_products", f"https://api.driffle.com/v1/products?query={q}")
probe("search", f"https://api.driffle.com/search?q={q}")
probe("products_search", f"https://api.driffle.com/products/search?query={q}")
probe("catalog", f"https://api.driffle.com/catalog?q={q}")
