import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch
import urllib.parse

h = chrome_fetch("https://www.gamivo.com/search/" + urllib.parse.quote("GTA V"), virtual_time_ms=20000, timeout=60)
# names from DOM (h2 headlines)
names = re.findall(r'<h2[^>]*data-page-nav-exclude[^>]*>([^<]+)</h2>', h)
# slugs from DOM
slugs = re.findall(r'class="overlay-link"[^>]*href="/product/([a-z0-9\-]+)"', h)
# prices from JSON
prices = re.findall(r'"lowestPrice":([\d.]+)', h)
print("names:", len(names), "slugs:", len(slugs), "prices:", len(prices))
for i in range(min(len(names), len(slugs), len(prices), 8)):
    print(f"  {names[i][:45]:47s} {slugs[i][:30]:32s} €{prices[i]}")
