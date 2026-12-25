import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
key = "7df4d638780c9b9369fc1de78a2154f21652f6c39e8b0a906e997f99dc68b6e7"
# full document endpoint
for url in [
    "https://msearch.electronicfirst.com/indexes/products/documents/1418",
    "https://msearch.electronicfirst.com/indexes/products/search?q=Elden+Ring&limit=1&attributesToRetrieve=*",
]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Authorization": f"Bearer {key}"})
    try:
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        # find price-like fields
        import re
        prices = re.findall(r'"(?:price|price_eur|min_price|final_price|cost|amount)"\s*:\s*"?([\d.]+)', b)
        print(f"[{url[:60]}] {r.status} len={len(b)} | price-fields={prices[:6]}")
    except Exception as e:
        print(f"[{url[:60]}] ERR {repr(e)[:90]}")
