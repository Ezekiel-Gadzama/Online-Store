import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

urls = [
    "https://www.kinguin.net/services/library/api/v1/products/search?phrase=GTA+V&size=5&page=0&sort=bestseller.total,DESC",
    "https://www.kinguin.net/catalog?search=GTA+V&size=24",
]
for u in urls:
    h = chrome_fetch(u, virtual_time_ms=12000, timeout=45)
    print("URL:", u[:70])
    print("len:", len(h))
    # is it JSON?
    m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
    if m:
        txt = m.group(1)
        print("JSON len:", len(txt), "|", txt[:300])
    elif h.strip().startswith("{"):
        print("raw JSON:", h[:300])
    else:
        # look for GTA products / lowPrice
        names = re.findall(r'"name":"([^"]{5,60})"', h)
        prices = re.findall(r'"lowPrice":"([\d.]+)"', h)
        print("names:", names[:5], "| lowPrices:", prices[:5])
