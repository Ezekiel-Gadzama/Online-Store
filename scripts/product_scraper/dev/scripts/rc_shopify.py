import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
url = "https://royalcdkeys.com/search/suggest.json?q=GTA+V&resources[type]=product&resources[limit]=20"
req = urllib.request.Request(url, headers=UA)
try:
    r = urllib.request.urlopen(req, timeout=30, context=ctx)
    b = r.read().decode("utf-8", "ignore")
    print("status", r.status, "len", len(b))
    j = json.loads(b)
    prods = j.get("resources", {}).get("results", {}).get("products", [])
    print("products:", len(prods))
    for p in prods[:8]:
        print("  ", p.get("title", "")[:50], "|", p.get("price"), p.get("price_max"), "|", p.get("url", "")[:50])
except Exception as e:
    print("ERR", repr(e)[:150])
