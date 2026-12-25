import urllib.request, ssl, json, io, sys, urllib.parse, uuid
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
uid = str(uuid.uuid4())
q = urllib.parse.quote("Elden Ring")

def get(url):
    req = urllib.request.Request(url, headers=UA)
    r = urllib.request.urlopen(req, timeout=20, context=ctx)
    return json.loads(r.read().decode("utf-8", "ignore"))

# find the search param
for param in ["search", "q", "keyword", "phrase", "name", "title"]:
    try:
        j = get(f"https://api.driffle.com/public/catalog/v2/products?{param}={q}&uId={uid}&page=1&limit=5")
        prods = j.get("products", [])
        first = prods[0]["title"][:50] if prods else "(none)"
        print(f"param '{param}': total={j.get('totalNumberOfProducts')} | first={first}")
    except Exception as e:
        print(f"param '{param}': ERR {repr(e)[:80]}")

# full product object structure
j = get(f"https://api.driffle.com/public/catalog/v2/products?uId={uid}&page=1&limit=1")
if j.get("products"):
    print("\nFULL PRODUCT OBJECT:")
    print(json.dumps(j["products"][0], ensure_ascii=False, indent=1)[:1200])
