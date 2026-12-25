import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_search.html", encoding="utf-8").read()
# find _source (Elasticsearch) product objects and their price fields
for m in re.finditer(r'_source', h):
    s = max(0, m.start()-50)
    seg = h[s:m.end()+400]
    if 'price' in seg.lower() or 'slug' in seg.lower():
        print(re.sub(r"\s+", " ", seg)[:420])
        break
# find all price-ish field names in the JSON
for pat in [r'"([a-zA-Z]*[Pp]rice[a-zA-Z]*)"\s*:\s*"?([\d.]+)"?']:
    hits = re.findall(pat, h)
    from collections import Counter
    names = Counter(k for k, v in hits)
    print(pat[:30], "field names:", dict(names.most_common(10)))
