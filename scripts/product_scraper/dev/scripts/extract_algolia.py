import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
t = open(d + r"\search.js", encoding="utf-8").read()
for kw in ["appId", "apiKey", "indexName", "algoliasearch", "applicationID", "APPLICATION_ID"]:
    for m in re.finditer(re.escape(kw), t, re.I):
        s = max(0, m.start()-80)
        print(f"[{kw} @{m.start()}]", t[s:m.end()+140].replace("\n"," "))
        print()
