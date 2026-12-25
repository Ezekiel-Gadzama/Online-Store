import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_search.html", encoding="utf-8").read()
# find price elements near product cards
for m in re.finditer(r'([\d]+[.,]\d{2})\s*€', h):
    s = max(0, m.start()-80)
    print("PRICE ctx:", re.sub(r"\s+", " ", h[s:m.end()+40])[:130])
    if m.start() > 200000:
        break
print("---- product links ----")
links = list(dict.fromkeys(re.findall(r'href="(/product/[a-z0-9\-]+)"', h)))
for l in links[:8]:
    print("  ", l)
