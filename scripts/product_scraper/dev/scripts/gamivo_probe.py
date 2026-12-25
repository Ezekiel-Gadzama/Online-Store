import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://www.gamivo.com/search/GTA%20V", virtual_time_ms=15000, timeout=50)
print("len", len(h))
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_sample.html", "w", encoding="utf-8").write(h)
# product cards: names + prices + links
for m in re.finditer(r'href="(/[a-z0-9\-/]{8,})"[^>]*>([^<]{5,60})</a>', h):
    print("LINK:", m.group(2).strip()[:50], "|", m.group(1)[:60])
# prices
prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£)', h)
print("prices:", prices[:10])
# __NEXT_DATA__ or json
for key in ["__NEXT_DATA__", "window.__NEXT_DATA__", "application/json"]:
    i = h.find(key)
    print(f"{key}: at {i}" if i>=0 else f"{key}: not found")
