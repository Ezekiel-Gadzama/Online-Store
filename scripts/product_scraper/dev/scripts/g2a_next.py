import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\g2a_sample.html", encoding="utf-8").read()
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
if m:
    j = json.loads(m.group(1))
    s = json.dumps(j, ensure_ascii=False)
    print("NEXT_DATA len:", len(s))
    # find product-related keys
    for pat in ["product", "search", "offer", "price", "title", "slug"]:
        hits = re.findall(r'"(\w*' + pat + r'\w*)"\s*:', s)
        if hits:
            print(f"'{pat}' keys:", list(dict.fromkeys(hits))[:10])
    # dump a chunk that looks like a product list
    i = s.lower().find('"products"')
    if i >= 0:
        print("\nproducts ctx:", s[i:i+600])
    else:
        # dump the pageProps keys
        pp = j.get("props", {}).get("pageProps", {})
        print("pageProps keys:", list(pp.keys())[:30])
