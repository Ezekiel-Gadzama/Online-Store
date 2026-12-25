import urllib.request, ssl, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
for url in [
    "https://www.electronicfirst.com/elden-ring-pc-steam-cd-key",
    "https://www.electronicfirst.com/product/elden-ring-pc-steam-cd-key",
]:
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        h = r.read().decode("utf-8", "ignore")
        price = re.search(r'([\d]+[.,]\d{2})\s*€', h)
        print(f"[{url}] {r.status} len={len(h)} | price={price.group(0) if price else None}")
    except Exception as e:
        print(f"[{url}] ERR {repr(e)[:90]}")
