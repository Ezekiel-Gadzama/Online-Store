import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for name, url in [
    ("suggestions", "https://www.g2a.com/search/api/v3/suggestions?q=GTA+V&itemsPerPage=10"),
    ("search_v3", "https://www.g2a.com/search/api/v3/search?query=GTA+V&page=1"),
]:
    h = chrome_fetch(url, virtual_time_ms=12000, timeout=45)
    print(f"=== {name} len={len(h)} ===")
    if h.startswith("__ERR__") or len(h) < 500:
        print("  EMPTY/ERR")
        continue
    m = re.search(r'<pre[^>]*>(.*?)</pre>', h, re.S)
    txt = m.group(1) if m else h
    print(txt[:500])
