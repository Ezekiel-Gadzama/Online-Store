import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://www.gamivo.com/search/GTA%20V", virtual_time_ms=25000, timeout=60)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_search.html", "w", encoding="utf-8").write(h)
i = h.find("Grand Theft Auto V Enhanced")
if i < 0:
    i = h.find("Grand Theft Auto V")
print(re.sub(r"\s+", " ", h[i-400:i+800])[:1100])
