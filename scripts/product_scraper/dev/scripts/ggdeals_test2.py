import io, sys, re, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://gg.deals/games/?title=" + urllib.parse.quote("Elden Ring"), virtual_time_ms=25000, timeout=60)
print("len", len(h))
cards = re.findall(r'<a class="main-image" href="/game/([a-z0-9\-]+)/".*?<a class="title-inner"[^>]*>([^<]+)</a>.*?Current price: </span>([\d,]+)€', h, re.S)
print("cards:", len(cards))
for slug, name, price in cards[:10]:
    print(f"  {name[:40]:42s} €{price}")
