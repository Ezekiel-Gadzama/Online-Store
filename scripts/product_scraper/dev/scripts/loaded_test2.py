import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
appid = "MUVYIB7TEY"
apikey = "36963c49f67c635e5da4da1ccedc194ebee27e99"

def q(index, query="GTA V"):
    url = f"https://{appid}-dsn.algolia.net/1/indexes/{index}/query"
    req = urllib.request.Request(url, data=json.dumps({"query": query, "hitsPerPage": 6}).encode(),
                                headers={"User-Agent": "Mozilla/5.0", "X-Algolia-Application-Id": appid,
                                         "X-Algolia-API-Key": apikey, "Content-Type": "application/json"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        j = json.loads(r.read().decode("utf-8", "ignore"))
        return j.get("hits", [])
    except urllib.error.HTTPError as e:
        return f"ERR {e.code} {e.read().decode('utf-8','ignore')[:150]}"
    except Exception as e:
        return f"ERR {repr(e)[:100]}"

for idx in ["magento2_default_products", "magento2_default", "magento2_default_pages"]:
    r = q(idx)
    if isinstance(r, str):
        print(idx, "->", r)
    elif r:
        print(idx, f"HITS {len(r)}:")
        for x in r[:5]:
            name = x.get("name") or x.get("title") or list(x.keys())[:5]
            print("   ", str(name)[:55])
        break
    else:
        print(idx, "-> 0 hits")
