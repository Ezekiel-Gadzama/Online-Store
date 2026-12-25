import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch
import urllib.parse

for name, url in [
    ("RoyalCDKeys", "https://royalcdkeys.com/search?query=GTA+V"),
    ("ElectronicFirst", "https://www.electronicfirst.com/search?q=GTA+V"),
    ("K4G", "https://www.k4g.com/search?query=GTA+V"),
]:
    h = chrome_fetch(url, virtual_time_ms=30000, timeout=60)
    names = re.findall(r'<h[1-4][^>]*>([^<]{5,70})</h[1-4]>', h)
    prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£)', h)
    gta = "Grand Theft" in h or "GTA V" in h
    print(f"[{name}] len={len(h)} | GTA={gta} | prices={len(prices)} | headings={names[:5]}")
