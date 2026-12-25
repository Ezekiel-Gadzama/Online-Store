import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()

appids = ["YHKEE6SVH6", "KNW0FVRB1T", "9KJWMFHWJW"]
keys = ["8aea46ff6c8a2fd4f620988101b97027", "53c8b008b36241408778615154a0d4eb", "ce701823e78c4301a35b7e07294d8730"]
indexes = ["magento2_default_products", "magento2_default", "prod_loaded_products"]

def try_algolia(appid, key, index, query="GTA V"):
    url = f"https://{appid}-dsn.algolia.net/1/indexes/{index}/query"
    req = urllib.request.Request(url, data=json.dumps({"query": query, "hitsPerPage": 10}).encode(),
                                headers={"User-Agent": "Mozilla/5.0",
                                         "X-Algolia-Application-Id": appid,
                                         "X-Algolia-API-Key": key,
                                         "Content-Type": "application/json"}, method="POST")
    r = urllib.request.urlopen(req, timeout=20, context=ctx)
    j = json.loads(r.read().decode("utf-8", "ignore"))
    return j.get("hits", [])

for appid in appids:
    for key in keys:
        for idx in indexes:
            try:
                hits = try_algolia(appid, key, idx)
                if hits:
                    print(f"[{appid}|{key[:8]}|{idx}] HITS {len(hits)}:")
                    for h in hits[:5]:
                        print("   ", str(h.get("name") or h.get("title") or list(h.keys())[:6])[:60], "|", h.get("price"))
                    sys.exit()
            except Exception as e:
                pass
print("no working combo found")
