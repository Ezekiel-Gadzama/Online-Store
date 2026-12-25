import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Content-Type": "application/json"}

def probe(name, url, method="GET", body=None):
    try:
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, headers=UA, method=method)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:200]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:110]}")

q = "GTA V"
probe("bestdeals", "https://www.g2a.com/best-deals/search-api", "POST", {"query": q})
probe("api_suggest", f"https://api.g2a.com/search/api/v3/suggestions?q={q}")
probe("www_suggest", f"https://www.g2a.com/search/api/v3/suggestions?q={q}&itemsPerPage=10")
