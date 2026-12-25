import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

h = chrome_fetch("https://royalcdkeys.com/search?query=GTA+V", virtual_time_ms=25000, timeout=60)
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\rc_headless.html", "w", encoding="utf-8").write(h)
print("len", len(h))
# __NEXT_DATA__ / JSON state / api
for key in ["__NEXT_DATA__", "application/json", "graphql", "/api/"]:
    i = h.find(key)
    print(f"{key}: at {i}" if i >= 0 else f"{key}: not found")
# product-ish data
for pat in [r'"price"', r'"title"', r'"slug"', r'data-product', r'product']:
    print(f"{pat}: {len(re.findall(pat, h))} occurrences")
# any GTA product
print("GTA in page:", "Grand Theft" in h or "gta" in h.lower())
