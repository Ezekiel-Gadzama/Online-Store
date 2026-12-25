import urllib.request, ssl, json, io, sys, re, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}

def probe(name, url, timeout=25):
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        b = r.read()
        ct = r.headers.get("Content-Type", "")
        txt = b.decode("utf-8", "ignore") if isinstance(b, bytes) else str(b)
        print(f"[{name}] {r.status} | {ct[:30]} | len={len(txt)}")
        # try json
        try:
            j = json.loads(txt)
            s = json.dumps(j, ensure_ascii=False)
            print(f"    JSON keys/sample: {s[:300]}")
        except Exception:
            print(f"    text sample: {txt[:150]}")
        return r.status, txt
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:140]}")
        return None, ""

q = urllib.parse.quote("GTA V")
# Kinguin public API
probe("kinguin_api", f"https://www.kinguin.net/services/library/api/v1/products/search?phrase={q}&size=5&page=0&sort=bestseller.total,DESC")
probe("kinguin_api2", f"https://kinguin.net/services/library/api/v1/products/search?phrase={q}&size=5")
# G2A suggestions
probe("g2a_suggest", f"https://www.g2a.com/search/api/v3/suggestions?q={q}&itemsPerPage=5")
probe("g2a_gateway", f"https://www.g2a.com/gateway/search?query={q}")
# GAMIVO
probe("gamivo_api", f"https://www.gamivo.com/api/search?query={q}")
