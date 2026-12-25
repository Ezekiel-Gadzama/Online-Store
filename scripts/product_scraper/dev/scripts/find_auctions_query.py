import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
t = open(d + r"\containers-ProductEntryPage.js", encoding="utf-8").read()

# find "auctions" occurrences with context to spot the GraphQL query
idxs = [m.start() for m in re.finditer(r'auctions', t)]
print("auctions count:", len(idxs))
# print contexts around auctions that look like query definitions
for i in idxs:
    seg = t[i-40:i+220]
    if '{' in seg or '(' in seg:
        print("-----", i, "-----")
        print(seg)
        print()
