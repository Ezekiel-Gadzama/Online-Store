import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://www.k4g.com/store/games?query=GTA+V", virtual_time_ms=25000, timeout=60)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\k4g_search.html", "w", encoding="utf-8").write(h)
print("len", len(h))
# product names + links
names = re.findall(r'<h[2-4][^>]*>([^<]{5,80})</h[2-4]>', h)
links = re.findall(r'href="(/product/[a-z0-9\-]+)"', h)
print("names:", names[:6])
print("product links:", list(dict.fromkeys(links))[:6])
# price patterns (any currency, any format)
prices = re.findall(r'([\d]+[.,]\d{2})\s*(?:€|\$|£|EUR|USD|GBP)', h)
print("prices:", prices[:10])
# look for a price field in embedded json
for pat in [r'"price"\s*:\s*"?([\d.]+)"?', r'"lowestPrice"[^\d]*([\d.]+)', r'"amount"[^\d]*([\d.]+)']:
    hits = re.findall(pat, h)
    if hits:
        print(pat, "->", hits[:8])
