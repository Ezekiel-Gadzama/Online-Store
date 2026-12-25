import urllib.request, ssl, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
req = urllib.request.Request("https://royalcdkeys.com/search?query=GTA+V",
                             headers={"User-Agent": "Mozilla/5.0"})
r = urllib.request.urlopen(req, timeout=30, context=ctx)
h = r.read().decode("utf-8", "ignore")
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\rc_sample.html", "w", encoding="utf-8").write(h)
print("len", len(h))
# find anchors with product-ish href
for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', h, re.S):
    u, inner = m.group(1), m.group(2)
    if "/products/" in u.lower():
        txt = re.sub(r"<[^>]+>", " ", inner)
        txt = re.sub(r"\s+", " ", txt).strip()
        print("PROD:", txt[:60], "|", u[:90])
# price patterns
prices = re.findall(r'(?:€|EUR|USD|\$|£)\s*([\d.,]+)', h)
print("price tokens:", prices[:20])
# json-ld product
for m in re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
    print("JSONLD:", m.group(1)[:200])
