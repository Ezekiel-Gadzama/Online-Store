import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch
import urllib.parse

h = chrome_fetch("https://gg.deals/games/?title=" + urllib.parse.quote("GTA V"), virtual_time_ms=25000, timeout=60)
# per-card: slug + name + price
cards = re.findall(r'<a class="main-image" href="/game/([a-z0-9\-]+)/".*?<a class="title-inner"[^>]*>([^<]+)</a>.*?Current price: </span>([\d,]+)€', h, re.S)
print("cards:", len(cards))
for slug, name, price in cards[:12]:
    print(f"  {name[:40]:42s} €{price}  /game/{slug}/")
