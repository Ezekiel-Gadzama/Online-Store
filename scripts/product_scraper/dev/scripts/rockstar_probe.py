import re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\rockstar_sample.html", encoding="utf-8").read()
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
if not m:
    print("no __NEXT_DATA__"); sys.exit()
j = json.loads(m.group(1))
s = json.dumps(j, ensure_ascii=False)
# find product entries with title + slug + price
for pat in [r'"title":"([^"]{3,50})"', r'"slug":"([^"]{3,50})"', r'"price"[^,}]{0,60}']:
    hits = re.findall(pat, s)
    print(pat[:25], "->", hits[:8])
# find a product object with title+slug+price together
i = s.find('"title"')
print("\ncontext:", s[i-100:i+300])
