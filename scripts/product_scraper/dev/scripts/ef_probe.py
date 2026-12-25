import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for url in [
    "https://www.electronicfirst.com/?s=GTA+V&post_type=product",
    "https://www.electronicfirst.com/search?query=GTA+V",
    "https://www.electronicfirst.com/store/search?q=GTA+V",
]:
    h = chrome_fetch(url, virtual_time_ms=20000, timeout=60)
    gta = "Grand Theft" in h or "GTA V" in h
    prices = len(re.findall(r'[\d]+[.,]\d{2}\s*(?:€|\$|£)', h))
    names = re.findall(r'<h[1-4][^>]*>([^<]{5,70})</h[1-4]>', h)
    print(f"[{url}] len={len(h)} | GTA={gta} | prices={prices} | headings={names[:4]}")
