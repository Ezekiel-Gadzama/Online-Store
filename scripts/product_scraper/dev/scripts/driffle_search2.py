import urllib.request, ssl, json, io, sys, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def probe(name, url):
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:250]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:110]}")

q = urllib.parse.quote("Elden Ring")
probe("full", f"https://search.driffle.com/recommend/search?q={q}&country=FI&currency=EUR&language=en&region=fi&page=1&limit=10&worksIn=false")
probe("query", f"https://search.driffle.com/recommend/search?query={q}&country=FI&currency=EUR&language=en")
probe("q_only", f"https://search.driffle.com/recommend/search?q={q}")
probe("searchQuery", f"https://search.driffle.com/recommend/search?searchQuery={q}")
