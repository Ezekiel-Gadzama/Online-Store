import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json", "Accept": "application/json"}

body = {"searchPhrase": "GTA V", "sortBy": "default", "hasAggregations": False,
        "filterTarget": "results-and-aggregations", "limit": 10}
req = urllib.request.Request("https://search.gamivo.com/_search/", data=json.dumps(body).encode(),
                             headers=UA, method="POST")
try:
    r = urllib.request.urlopen(req, timeout=25, context=ctx)
    b = r.read().decode("utf-8", "ignore")
    print("status", r.status, "len", len(b))
    print(b[:800])
except Exception as e:
    print("ERR", repr(e)[:200])
    if hasattr(e, "read"):
        print(e.read().decode("utf-8", "ignore")[:300])
