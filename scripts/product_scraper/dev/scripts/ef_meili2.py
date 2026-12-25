import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
host = "https://msearch.electronicfirst.com"
key = "7df4d638780c9b9369fc1de78a2154f21652f6c39e8b0a906e997f99dc68b6e7"
url = f"{host}/indexes/products/search?q=GTA+V&limit=10"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Authorization": f"Bearer {key}"})
try:
    r = urllib.request.urlopen(req, timeout=25, context=ctx)
    b = r.read().decode("utf-8", "ignore")
    j = json.loads(b)
    hits = j.get("hits", [])
    print("hits:", len(hits))
    for p in hits[:8]:
        keys = list(p.keys())
        name = p.get("name") or p.get("title") or p.get("product_name") or "(see keys)"
        price = p.get("price") or p.get("min_price") or p.get("finalPrice")
        print("   ", str(name)[:45], "|", price, "| keys:", keys[:8])
except Exception as e:
    print("ERR", repr(e)[:150])
