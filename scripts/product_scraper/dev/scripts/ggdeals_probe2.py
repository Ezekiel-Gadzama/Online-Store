import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for url in [
    "https://gg.deals/games/?title=GTA+V",
    "https://gg.deals/game/grand-theft-auto-v/",
    "https://gg.deals/",
]:
    h = chrome_fetch(url, virtual_time_ms=25000, timeout=60)
    title = re.search(r"<title[^>]*>(.*?)</title>", h, re.S)
    t = title.group(1).strip()[:50] if title else ""
    gta = "Grand Theft" in h or "GTA V" in h
    prices = len(re.findall(r'[\d]+[.,]\d{2}\s*(?:€|\$|£)', h))
    # api / next data
    for key in ["__NEXT_DATA__", "api.gg.deals", "/api/", "graphql"]:
        if key in h:
            print(f"  [{url}] has {key}")
    print(f"[{url}] len={len(h)} | title={t!r} | GTA={gta} | prices={prices}")
