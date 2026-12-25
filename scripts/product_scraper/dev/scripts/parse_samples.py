import re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
for name in ["driffle", "rockstar"]:
    h = open(rf"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\{name}_sample.html", encoding="utf-8").read()
    print(f"===== {name} =====")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if m:
        print("has __NEXT_DATA__, len", len(m.group(1)))
        try:
            j = json.loads(m.group(1))
            print(json.dumps(j, ensure_ascii=False)[:800])
        except Exception as e:
            print("parse err", e)
    # look for price strings with context
    for mm in re.finditer(r'.{40}(?:\$|€|£)\s?[\d.,]+.{10}', h):
        print("  PRICECTX:", mm.group(0).replace("\n", " ")[:120])
    # look for product urls
    urls = set(re.findall(r'href="(/[a-z0-9\-]{8,}/[a-z0-9\-]{5,})"', h))
    print("  product-ish hrefs:", list(urls)[:6])
