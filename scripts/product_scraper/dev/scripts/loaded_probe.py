import urllib.request, ssl, re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        return r.status, r.read().decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", repr(e)[:100]

st, h = get("https://loaded.com/")
print("homepage:", st, "len", len(h) if isinstance(h, str) else "")
if st == 200:
    markers = [m for m in ["shopify", "woocommerce", "magento", "shopware", "meilisearch", "algolia", "__NEXT_DATA__"] if m in h.lower()]
    print("markers:", markers)
    # search suggest (shopify)
    st2, b2 = get("https://loaded.com/search/suggest.json?q=GTA+V&resources[type]=product&resources[limit]=5")
    print("shopify suggest:", st2, b2[:120])
    # search page
    st3, b3 = get("https://loaded.com/search?q=GTA+V")
    print("search page:", st3, len(b3) if isinstance(b3, str) else "")
