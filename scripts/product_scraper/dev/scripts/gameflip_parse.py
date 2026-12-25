import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://gameflip.com/shop?query=GTA+V", virtual_time_ms=25000, timeout=60)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gameflip.html", "w", encoding="utf-8").write(h)
# product data: Gameflip uses a specific structure
for pat in [r'"title":"([^"]{5,70})"', r'"price"[^,}]{0,60}', r'"slug":"([^"]{3,60})"', r'__NEXT_DATA__', r'"listings"']:
    hits = re.findall(pat, h)
    print(pat[:30], "->", len(hits), hits[:4] if hits else "")
# GTA in page
print("GTA:", "Grand Theft" in h or "gta" in h.lower())
