import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\driffle_headless.html", encoding="utf-8").read()
# find product cards in the body: price + name + link
# Driffle product urls likely /product/<slug> or /game/<slug>
for pat in [r'href="(/[a-z0-9\-/]{6,})"', r'href="(https://www\.driffle\.com/[a-z0-9\-/]+)"']:
    urls = list(dict.fromkeys(re.findall(pat, h)))
    print(pat[:30], "->", urls[:12])
# price-ish text near product
for m in re.finditer(r'([\d]+[.,]\d{2})\s*(EUR|€|\$|GBP|£|USD)', h):
    s = max(0, m.start()-60)
    print("PRICE:", re.sub(r"\s+"," ",h[s:m.end()+20])[:110])
    break  # just a couple
# look for "grand theft" context
i = h.lower().find("grand theft")
if i >= 0:
    print("GTA ctx:", re.sub(r"\s+"," ",h[i-80:i+120])[:200])
