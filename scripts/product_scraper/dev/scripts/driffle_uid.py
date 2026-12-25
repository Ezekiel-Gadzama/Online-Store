import urllib.request, ssl, json, io, sys, urllib.parse, uuid
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def probe(name, url):
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:400]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:110]}")

uid = str(uuid.uuid4())
q = urllib.parse.quote("Elden Ring")
probe("uid1", f"https://search.driffle.com/recommend/search?q={q}&uId={uid}")
probe("uid2", f"https://search.driffle.com/recommend/search?q={q}&uId={uid}&country=FI&currency=EUR&language=en&page=1&limit=10")
