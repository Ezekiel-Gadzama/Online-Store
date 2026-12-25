import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

u = "https://www.kinguin.net/services/library/api/v1/products/search?phrase=Elden+Ring&size=2&page=0&sort=bestseller.total,DESC"
h = chrome_fetch(u, virtual_time_ms=12000, timeout=45)
m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
j = json.loads(m.group(1) if m else h)
for p in j["_embedded"]["products"]:
    print("name:", p["name"][:60])
    print("  price:", p.get("price"))
    print("  externalId:", p.get("externalId"), "| id:", p.get("id"))
    print("  urlKey:", p.get("attributes", {}).get("urlKey"))
    print("  wholesale.lowestPrice:", p.get("wholesale", {}).get("lowestPrice"))
    print("  _links:", json.dumps(p.get("_links", {}), ensure_ascii=False)[:300])
    print("  categories:", json.dumps(p.get("categories", [])[:3], ensure_ascii=False)[:200])
    print()
