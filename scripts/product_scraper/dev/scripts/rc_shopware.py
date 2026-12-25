import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Content-Type": "application/json"}

def probe(name, url, method="GET", body=None, headers=None):
    try:
        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, headers=headers or UA, method=method)
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:200]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:120]}")

probe("storeapi_get", "https://royalcdkeys.com/store-api/search?search=GTA+V")
probe("storeapi_post", "https://royalcdkeys.com/store-api/search", "POST", {"search": "GTA V"})
# check the HTML for sw-access-key
try:
    req = urllib.request.Request("https://royalcdkeys.com/", headers={"User-Agent": "Mozilla/5.0"})
    r = urllib.request.urlopen(req, timeout=20, context=ctx)
    h = r.read().decode("utf-8", "ignore")
    import re
    m = re.search(r'sw-access-key["\']?\s*[:=]\s*["\']?([A-Za-z0-9]+)', h)
    print("sw-access-key found:", m.group(1) if m else None)
except Exception as e:
    print("homepage ERR", repr(e)[:80])
