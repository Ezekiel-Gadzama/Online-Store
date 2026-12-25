import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
key = "7df4d638780c9b9369fc1de78a2154f21652f6c39e8b0a906e997f99dc68b6e7"
url = "https://msearch.electronicfirst.com/indexes/products/search?q=Elden+Ring&limit=2&attributesToRetrieve=*"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Authorization": f"Bearer {key}"})
r = urllib.request.urlopen(req, timeout=25, context=ctx)
j = json.loads(r.read().decode("utf-8", "ignore"))
for p in j.get("hits", [])[:1]:
    # find price-ish keys
    for k, v in p.items():
        if any(s in k.lower() for s in ["price", "amount", "cost", "eur", "usd", "gbp"]):
            print(f"  {k} = {v}")
    print("  title =", p.get("titles", {}).get("en"))
    print("  slug =", p.get("slug"))
