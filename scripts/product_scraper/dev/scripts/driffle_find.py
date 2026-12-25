import re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\driffle_sample.html", encoding="utf-8").read()
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
j = json.loads(m.group(1))

def find_keys(obj, keys, path="", depth=0):
    if depth > 6:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in keys:
                print(f"{path}.{k} -> {json.dumps(v, ensure_ascii=False)[:150]}")
            find_keys(v, keys, f"{path}.{k}", depth+1)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:3]):
            find_keys(v, keys, f"{path}[{i}]", depth+1)

# look for search result / product structure
find_keys(j, {"products", "searchResults", "items", "hits", "results", "slug", "title", "name", "price", "priceWithCurrency", "finalPrice"})
