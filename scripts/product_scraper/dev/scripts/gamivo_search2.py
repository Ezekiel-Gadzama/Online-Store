import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for url in [
    "https://www.gamivo.com/search?q=GTA+V",
    "https://www.gamivo.com/search/GTA%20V",
]:
    h = chrome_fetch(url, virtual_time_ms=25000, timeout=60)
    prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£)', h)
    titles = re.findall(r'<h[1-4][^>]*>([^<]{5,60})</h[1-4]>', h)
    print(f"[{url}] len={len(h)} | prices={len(prices)} | headings={titles[:6]}")
    if prices:
        print("   sample:", prices[:6])
