import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch
import urllib.parse

q = urllib.parse.quote("GTA V")
h = chrome_fetch(f"https://www.kinguin.net/catalog?search={q}&size=24", virtual_time_ms=10000, timeout=45)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\kinguin_sample.html", "w", encoding="utf-8").write(h)
print("len", len(h))
# product cards: find links with product names and prices
# Kinguin product links look like /<slug> with a title; look for "gta-v" or similar in hrefs
hrefs = set(re.findall(r'href="(/[a-z0-9\-]{5,})"', h))
gta_hrefs = [x for x in hrefs if 'gta' in x.lower() or 'grand-theft' in x.lower()]
print("gta hrefs:", gta_hrefs[:10])
# json-ld / embedded json
for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
    print("JSONLD:", m.group(1)[:200])
# look for price patterns
prices = re.findall(r'([\d]+[.,][\d]{2})\s*(?:EUR|€|\$|GBP|£)', h)
print("price tokens:", prices[:15])
