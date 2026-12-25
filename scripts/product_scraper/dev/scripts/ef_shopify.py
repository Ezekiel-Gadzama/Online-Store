import urllib.request, ssl, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def probe(name, url):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:150]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:90]}")

probe("EF_suggest", "https://www.electronicfirst.com/search/suggest.json?q=GTA+V&resources[type]=product&resources[limit]=5")
probe("Loaded_suggest", "https://loaded.gg/search/suggest.json?q=GTA+V&resources[type]=product&resources[limit]=5")
probe("Loaded_shopify", "https://loaded.gg/search/suggest.json?q=test")
