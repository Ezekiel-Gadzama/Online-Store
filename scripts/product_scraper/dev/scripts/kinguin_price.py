import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

u = "https://www.kinguin.net/services/library/api/v1/products/search?phrase=Elden+Ring&size=2&page=0&sort=bestseller.total,DESC"
h = chrome_fetch(u, virtual_time_ms=12000, timeout=45)
m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
j = json.loads(m.group(1) if m else h)
p = j["_embedded"]["products"][0]
print("TOP KEYS:", list(p.keys()))
# find price and url-ish fields anywhere
def walk(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if re.search(r'price|url|slug|category|qty|stock|eur|amount', k, re.I):
                if isinstance(v, (str, int, float)):
                    print(f"  {path}.{k} = {v}")
            walk(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:3]):
            walk(v, f"{path}[{i}]")
walk(p)
