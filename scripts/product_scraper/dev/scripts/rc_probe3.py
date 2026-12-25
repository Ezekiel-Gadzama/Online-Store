import urllib.request, ssl, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

for url in [
    "https://royalcdkeys.com/search?search=GTA+V",
    "https://royalcdkeys.com/search?query=GTA+V",
]:
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=30, context=ctx)
        h = r.read().decode("utf-8", "ignore")
        print(f"[{url}] {r.status} len={len(h)}")
        # framework hints
        for key in ["__NEXT_DATA__", "shopware", "magento", "woocommerce", "graphql", "/api/", "data-product", "product-box"]:
            c = h.count(key)
            if c:
                print(f"   {key}: {c}")
        # product names
        names = re.findall(r'class="[^"]*product-name[^"]*"[^>]*>([^<]{5,60})</', h)
        print("   product names:", names[:5])
        # prices
        prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£)', h)
        print("   prices:", prices[:6])
    except Exception as e:
        print(f"[{url}] ERR {repr(e)[:100]}")
