import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch
import urllib.parse

h = chrome_fetch("https://www.k4g.com/store/games?query=" + urllib.parse.quote("GTA V"), virtual_time_ms=25000, timeout=60)
names = re.findall(r'<div class="CardCover_coverWrapper__[^"]*" title="([^"]+)"', h)
slugs = re.findall(r'href="/product/([a-zA-Z0-9\-]+)"', h)
prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£|EUR|USD|GBP)', h)
# dedupe slugs (each appears twice: cover + title link)
slugs = list(dict.fromkeys(slugs))
print("names:", len(names), "slugs:", len(slugs), "prices:", len(prices))
for i in range(min(len(names), len(slugs), len(prices), 10)):
    print(f"  {names[i][:40]:42s} €{prices[i]}  {slugs[i][:30]}")
