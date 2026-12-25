import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\g2a_sample.html", encoding="utf-8").read()

# prices: G2A uses € or $ with "from" or per-offer
prices = re.findall(r'(?:from\s*)?[\$€£]\s*([\d]+[.,]\d{2})', h)
print("price tokens:", prices[:20])

# product names: look for <a> with long text (game titles)
names = re.findall(r'<a[^>]+href="(/[a-z0-9\-]{10,})"[^>]*>\s*([^<]{8,60})\s*</a>', h)
print("product-ish links:", names[:10])

# embedded __NEXT_DATA__ or similar
for key in ["__NEXT_DATA__", "__APOLLO_STATE__", "window.__", "application/json"]:
    i = h.find(key)
    print(f"{key}: found at {i}" if i >= 0 else f"{key}: not found")

# search for "lowestPrice" or "price" in embedded json
for pat in ["lowestPrice", "price", "amount", "title", "offerId"]:
    hits = re.findall(r'"{pat}"\s*:\s*"?([\d.]+|"[^"]{3,40}")?', h)
    if hits:
        print(f"'{pat}':", hits[:6])
