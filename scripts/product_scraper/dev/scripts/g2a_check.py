import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\g2a_sample.html", encoding="utf-8").read()
# any currency symbols at all?
for sym in ["€", "$", "£", "from", "price", "lowestPrice", "amount"]:
    c = h.count(sym)
    if c:
        print(f"{sym!r}: {c} occurrences")
# how many "Grand Theft Auto" occurrences (products vs suggestion)
print("'Grand Theft Auto' count:", h.count("Grand Theft Auto"))
# find contexts with prices
for m in re.finditer(r'(?:€|\$|£)\s?[\d,\.]+', h):
    s = max(0, m.start()-50)
    print("PRICECTX:", re.sub(r"\s+", " ", h[s:m.end()+30])[:110])
    break
# does the page have a "no results" or "loading" or product grid?
for pat in ["loading", "product-grid", "search-result", "no results", "offers"]:
    print(f"{pat}: {h.count(pat)}")
