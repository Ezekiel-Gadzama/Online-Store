import urllib.request, ssl, re, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()

def get(u):
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    r = urllib.request.urlopen(req, timeout=40, context=ctx)
    return r.read().decode("utf-8", "ignore")

slug = "rockstar-social-club-grand-theft-auto-v-enhanced-pc-rockstar-games-launcher-key-global"
for prefix in ["https://www.eneba.com/", "https://www.eneba.com/us/"]:
    html = get(prefix + slug)
    m = re.search(r'<script id="__APOLLO_STATE__" type="application/json">(.*?)</script>', html, re.S)
    j = json.loads(m.group(1)) if m else {}
    aucs = [v for k, v in j.items() if k.startswith("Auction::")]
    cur = set()
    amounts = []
    for a in aucs:
        for k in a:
            if k.startswith("price("):
                mm = re.search(r'currency\\?":\\?"(\w+)', k)
                cur.add(mm.group(1) if mm else "?")
                amounts.append(a[k]["amount"])
    print(prefix, "-> currencies:", cur, "| amounts(cents):", amounts[:3])
