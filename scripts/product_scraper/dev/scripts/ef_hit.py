import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
url = "https://msearch.electronicfirst.com/indexes/products/search?q=Elden+Ring&limit=3"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Authorization": "Bearer 7df4d638780c9b9369fc1de78a2154f21652f6c39e8b0a906e997f99dc68b6e7"})
r = urllib.request.urlopen(req, timeout=25, context=ctx)
j = json.loads(r.read().decode("utf-8", "ignore"))
for p in j.get("hits", [])[:2]:
    print(json.dumps(p, ensure_ascii=False, indent=1)[:1200])
    print("----")
