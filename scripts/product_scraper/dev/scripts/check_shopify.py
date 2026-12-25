import urllib.request, ssl, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        return r.status, r.read().decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", repr(e)[:100]

# check platform + shopify suggest endpoint
stores = {
    "ElectronicFirst": "https://www.electronicfirst.com",
    "Loaded": "https://loaded.gg",
    "Gameflip": "https://gameflip.com",
}
for name, base in stores.items():
    st, h = get(base)
    if st != 200:
        print(f"[{name}] {st} {h[:60]}")
        continue
    markers = []
    for m in ["shopify", "woocommerce", "magento", "shopware", "wp-content", "prestashop", "__NEXT_DATA__", "nuxt"]:
        if m in h.lower():
            markers.append(m)
    print(f"[{name}] len={len(h)} platform-markers={markers}")
    # test shopify suggest
    st2, b2 = get(base + "/search/suggest.json?q=GTA+V&resources[type]=product&resources[limit]=5")
    if st2 == 200 and "products" in b2.lower():
        print(f"   -> Shopify suggest WORKS: {b2[:120]}")
    else:
        print(f"   -> suggest: {st2} {b2[:80]}")
