import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

tests = [
    ("Loaded", "https://loaded.gg/search?query=GTA+V"),
    ("Loaded2", "https://loaded.gg/?s=GTA+V"),
    ("Gameflip", "https://gameflip.com/search?q=GTA+V"),
    ("Gameflip2", "https://gameflip.com/shop?query=GTA+V"),
    ("ElectronicFirst", "https://www.electronicfirst.com/search?q=GTA+V"),
    ("ElectronicFirst2", "https://www.electronicfirst.com/products?search=GTA+V"),
]
for name, url in tests:
    h = chrome_fetch(url, virtual_time_ms=20000, timeout=60)
    title = re.search(r"<title[^>]*>(.*?)</title>", h, re.S)
    t = title.group(1).strip()[:40] if title else ""
    gta = "Grand Theft" in h or "GTA V" in h or "gta-5" in h.lower()
    prices = len(re.findall(r'[\d]+[.,]\d{2}\s*(?:€|\$|£)', h))
    print(f"[{name}] len={len(h)} | title={t!r} | GTA={gta} | prices={prices}")
