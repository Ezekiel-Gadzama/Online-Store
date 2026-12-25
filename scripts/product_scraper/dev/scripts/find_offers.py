import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
txt = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\sample_detail.html", encoding="utf-8").read()

def ctx(pat, before=120, after=400, flags=re.S, maxn=3):
    print(f"\n########## pattern: {pat!r} ##########")
    for i, m in enumerate(re.finditer(pat, txt, flags)):
        s = max(0, m.start()-before)
        print(f"--- match {i} @ {m.start()} ---")
        print(txt[s:m.end()+after])
        if i+1 >= maxn: break

for p in ["__APOLLO_STATE__", "__NEXT_DATA__", "window.__", "initialState", "APOLLO_STATE", "self.__"]:
    print(p, "count:", len(re.findall(re.escape(p), txt)))

# find script tags with big JSON
for i, m in enumerate(re.finditer(r'<script[^>]*>(.*?)</script>', txt, re.S)):
    body = m.group(1).strip()
    if len(body) > 2000 and ('product' in body or 'offer' in body or 'price' in body):
        print(f"\n=== BIG SCRIPT #{i} len={len(body)} startswith={body[:80]!r}")

# region / platform hints
ctx(r'"region"', maxn=2)
ctx(r'"name"\s*:\s*"UNITED STATES"', maxn=1)
