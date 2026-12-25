import re, io, sys, base64, json, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\loaded_search.html", encoding="utf-8").read()
appid = re.search(r'applicationId":"([A-Z0-9]{10})"', h).group(1)
apikey_enc = re.search(r'apiKey":"([^"]+)"', h).group(1)
# decode api key (base64)
try:
    apikey = base64.b64decode(apikey_enc).decode("utf-8", "ignore")
except Exception:
    apikey = apikey_enc
print("appId:", appid, "| index: magento2_default_products | key decoded:", apikey[:40])
# priceKey
pk = re.search(r'priceKey["\']?\s*[:=]\s*["\']([^"\']+)', h)
print("priceKey:", pk.group(1) if pk else "?")
# test algolia
ctx = ssl._create_unverified_context()
url = f"https://{appid}-dsn.algolia.net/1/indexes/magento2_default_products/query"
req = urllib.request.Request(url, data=json.dumps({"query": "GTA V", "hitsPerPage": 8}).encode(),
                            headers={"User-Agent": "Mozilla/5.0", "X-Algolia-Application-Id": appid,
                                     "X-Algolia-API-Key": apikey, "Content-Type": "application/json"}, method="POST")
try:
    r = urllib.request.urlopen(req, timeout=25, context=ctx)
    j = json.loads(r.read().decode("utf-8", "ignore"))
    hits = j.get("hits", [])
    print("hits:", len(hits))
    for x in hits[:6]:
        name = x.get("name") or x.get("title") or x.get("url")
        print("   ", str(name)[:50], "|", {k: v for k, v in x.items() if 'price' in k.lower() or k in ('url','slug')})
except Exception as e:
    print("ERR", repr(e)[:150])
