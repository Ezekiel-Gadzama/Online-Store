import urllib.request, ssl, json, io, sys, re, base64
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\loaded_search.html", encoding="utf-8").read()
appid = re.search(r'applicationId":"([A-Z0-9]+)"', h).group(1)
key = base64.b64decode(re.search(r'apiKey":"([^"]+)"', h).group(1)).decode()

def q(index):
    url = f"https://{appid}-dsn.algolia.net/1/indexes/{index}/query"
    req = urllib.request.Request(url, data=json.dumps({"query": "GTA V", "hitsPerPage": 8}).encode(),
                                headers={"User-Agent": "Mozilla/5.0", "X-Algolia-Application-Id": appid,
                                         "X-Algolia-API-Key": key, "Content-Type": "application/json"}, method="POST")
    try:
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        j = json.loads(r.read().decode("utf-8", "ignore"))
        return j.get("hits", [])
    except urllib.error.HTTPError as e:
        return f"ERR {e.code} {e.read().decode('utf-8','ignore')[:120]}"
    except Exception as e:
        return f"ERR {repr(e)[:90]}"

for idx in ["magento2_default_products", "magento2_default"]:
    r = q(idx)
    if isinstance(r, str):
        print(idx, "->", r)
    else:
        print(idx, f"HITS {len(r)}:")
        for x in r[:6]:
            name = x.get("name") or x.get("title") or list(x.keys())[:6]
            price = x.get("price") or x.get("price.EUR.default")
            print("   ", str(name)[:55], "|", price)
        break
