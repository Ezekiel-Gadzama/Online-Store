import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for name, base in [("ElectronicFirst", "https://www.electronicfirst.com"),
                   ("Loaded", "https://loaded.gg")]:
    url = base + "/search/suggest.json?q=GTA+V&resources[type]=product&resources[limit]=8"
    h = chrome_fetch(url, virtual_time_ms=15000, timeout=50)
    m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
    txt = m.group(1) if m else h
    print(f"[{name}] len={len(h)}")
    try:
        j = json.loads(txt)
        prods = j.get("resources", {}).get("results", {}).get("products", [])
        print(f"   products: {len(prods)}")
        for p in prods[:5]:
            print("     ", p.get("title", "")[:45], "|", p.get("price"))
    except Exception as e:
        print("   not JSON:", txt[:100])
