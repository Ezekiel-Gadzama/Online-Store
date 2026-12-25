import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://gg.deals/games/?title=GTA+V", virtual_time_ms=25000, timeout=60)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ggdeals_search.html", "w", encoding="utf-8").write(h)
print("len", len(h))
# product links + names + prices
for m in re.finditer(r'href="(/game/[a-z0-9\-]+/?)"', h):
    print("GAME LINK:", m.group(1))
    break
# find a product card context
i = h.find("Grand Theft Auto V")
if i >= 0:
    print("\nGTA ctx:", re.sub(r"\s+", " ", h[max(0,i-100):i+500])[:550])
# json-ld / api
for key in ["__NEXT_DATA__", "application/ld+json", "/api/"]:
    c = h.count(key)
    print(f"{key}: {c}")
