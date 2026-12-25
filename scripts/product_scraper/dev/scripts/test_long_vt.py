import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for name, url in [
    ("GAMIVO", "https://www.gamivo.com/search/GTA%20V"),
    ("G2A", "https://www.g2a.com/search?query=GTA+V"),
]:
    h = chrome_fetch(url, virtual_time_ms=40000, timeout=70)
    prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£)', h)
    gta_products = h.count("Grand Theft Auto")
    print(f"[{name}] len={len(h)} | prices={len(prices)} | GTA_mentions={gta_products}")
    if prices:
        print("   sample prices:", prices[:8])
