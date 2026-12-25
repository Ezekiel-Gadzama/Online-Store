import urllib.request, ssl, json, io, sys, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Content-Type": "application/json"}

def probe(name, url, method="GET", body=None):
    try:
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, headers=UA, method=method)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:220]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:100]}")

q = urllib.parse.quote("Elden Ring")
probe("recommend_search", f"https://api.driffle.com/api/recommend/search?q={q}")
probe("catalog_v2", f"https://api.driffle.com/api/public/catalog/v2/products?query={q}")
probe("catalog_v2_q", f"https://api.driffle.com/api/public/catalog/v2/products?q={q}")
probe("search_api", f"https://api.driffle.com/api/search?q={q}")
probe("public_search", f"https://api.driffle.com/api/public/search?q={q}")
