import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for name, url in [
    ("GAMIVO", "https://www.gamivo.com/search/GTA%20V"),
    ("ElectronicFirst", "https://www.electronicfirst.com/search?q=GTA+V"),
    ("G2A", "https://www.g2a.com/search?query=GTA+V"),
    ("RoyalCDKeys", "https://royalcdkeys.com/search?query=GTA+V"),
]:
    h = chrome_fetch(url, virtual_time_ms=16000, timeout=50)
    if h.startswith("__ERR__") or len(h) < 1000:
        print(f"[{name}] ERR/empty len={len(h)}")
        continue
    title = re.search(r"<title[^>]*>(.*?)</title>", h, re.S)
    t = title.group(1).strip()[:40] if title else ""
    blocked = "Just a moment" in h or "Attention Required" in h or "challenge" in h.lower()
    gta = "Grand Theft" in h or "GTA V" in h
    prices = len(re.findall(r'[\d]+[.,]\d{2}\s*(?:€|\$|£)', h))
    print(f"[{name}] len={len(h)} | title={t!r} | blocked={blocked} | GTA={gta} | prices={prices}")
