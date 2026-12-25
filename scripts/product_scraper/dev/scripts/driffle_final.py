import urllib.request, ssl, json, io, sys, urllib.parse, uuid
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
uid = str(uuid.uuid4())

def probe(name, url):
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:250]}")
    except urllib.error.HTTPError as e:
        print(f"[{name}] {e.code} | {e.read().decode('utf-8','ignore')[:180]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:100]}")

q = urllib.parse.quote("Elden Ring")
# catalog v2 with search + uId
probe("cat1", f"https://api.driffle.com/public/catalog/v2/products?query={q}&uId={uid}")
probe("cat2", f"https://api.driffle.com/public/catalog/v2/products/search?q={q}&uId={uid}")
# search.driffle.com with proper searchQuery
probe("sug", f"https://search.driffle.com/recommend/search?searchQuery={q}&uId={uid}&country=FI&currency=EUR&language=en")
# maybe the products search is on search.driffle.com
probe("search_prod", f"https://search.driffle.com/products/search?q={q}&uId={uid}")
