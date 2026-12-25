import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_search.html", encoding="utf-8").read()
# find embedded JSON with product data (Angular SSR state)
# look for a JSON blob containing "lowestPrice" and "slug"
for m in re.finditer(r'\{[^{}]*"lowestPrice"[^{}]*\}', h):
    seg = m.group(0)
    if '"slug"' in seg or '"name"' in seg or '"title"' in seg:
        print("OBJ:", seg[:300])
        break
# broader: find "slug" + "lowestPrice" proximity
i = h.find('"lowestPrice"')
print("\ncontext around lowestPrice:", re.sub(r"\s+", " ", h[i-200:i+200]))
