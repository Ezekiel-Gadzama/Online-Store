import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

u = "https://www.kinguin.net/services/library/api/v1/products/search?phrase=GTA+V&size=3&page=0&sort=bestseller.total,DESC"
h = chrome_fetch(u, virtual_time_ms=12000, timeout=45)
m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
txt = m.group(1) if m else h
j = json.loads(txt)
prods = j.get("_embedded", {}).get("products", [])
print("count:", len(prods))
if prods:
    p = prods[0]
    print(json.dumps(p, ensure_ascii=False, indent=1)[:1500])
