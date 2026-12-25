import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch
import urllib.parse

q = urllib.parse.quote("GTA V")
stores = {
    "G2A": f"https://www.g2a.com/search?query={q}",
    "Kinguin": f"https://www.kinguin.net/catalog?search={q}",
    "GAMIVO": f"https://www.gamivo.com/search/{q}",
    "K4G": f"https://www.k4g.com/search?query={q}",
    "RoyalCDKeys": f"https://royalcdkeys.com/search?query={q}",
    "Driffle": f"https://www.driffle.com/search?q={q}",
    "Loaded": f"https://loaded.gg/search?q={q}",
    "Gameflip": f"https://gameflip.com/search?q={q}",
    "ElectronicFirst": f"https://www.electronicfirst.com/search?q={q}",
    "Rockstar": f"https://store.rockstargames.com/en/search?q={q}",
}

for name, url in stores.items():
    h = chrome_fetch(url, virtual_time_ms=8000, timeout=35)
    if h.startswith("__ERR__"):
        print(f"[{name}] ERR {h[:80]}")
        continue
    title = re.search(r"<title[^>]*>(.*?)</title>", h, re.S)
    t = title.group(1).strip()[:50] if title else ""
    has_gta = "Grand Theft" in h or "GTA V" in h or "gta-v" in h.lower()
    prices = re.findall(r'[\d]+[.,][\d]{2}\s*(?:€|\$|£|EUR|USD|GBP)', h)
    print(f"[{name}] len={len(h)} | title={t!r} | GTA={has_gta} | price_tokens={len(prices)}")
