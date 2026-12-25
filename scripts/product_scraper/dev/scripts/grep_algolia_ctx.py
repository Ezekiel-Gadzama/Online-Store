import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
for fn in ["main.js", "data.js", "1177.js", "8055.js", "1919.js", "893.js", "5737.js", "4000.js"]:
    try:
        t = open(d + "\\" + fn, encoding="utf-8", errors="ignore").read()
    except Exception:
        continue
    for m in re.finditer(r'algoliasearch|applicationID|appId|searchClient|initIndex|indexName', t):
        s = max(0, m.start()-120)
        seg = t[s:m.end()+160]
        # only show if it looks like config (contains quotes/ids)
        if re.search(r'["\'][A-Za-z0-9_-]{6,40}["\']', seg):
            print(f"[{fn}]", seg.replace("\n", " "))
            print()
