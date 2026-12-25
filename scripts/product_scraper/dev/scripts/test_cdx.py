import urllib.request, ssl, json, io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, timeout=120):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        return r.status, r.read()
    except Exception as e:
        return "ERR", repr(e)[:200]

cdx = ("http://web.archive.org/cdx/search/cdx?url=eneba.com&matchType=domain"
       "&output=json&fl=original&collapse=urlkey&limit=3000"
       "&filter=statuscode:200")
st, b = get(cdx)
print("CDX status", st, "len", len(b) if isinstance(b, bytes) else b)
if isinstance(b, bytes):
    txt = b.decode("utf-8", "ignore")
    rows = txt.strip().splitlines()
    print("rows", len(rows))
    urls = []
    for line in rows[1:]:
        # original is last JSON field
        try:
            j = json.loads(line)
            u = j[0]
        except Exception:
            m = re.search(r'([a-z]+://[^"]*eneba\.com/[^"]*)', line)
            u = m.group(1) if m else None
        if u:
            urls.append(u)
    print("urls", len(urls))
    # classify: product-like vs other
    def is_product(u):
        p = u.split("eneba.com/")[-1].split("?")[0]
        if not p: return False
        if p.split("/")[0] in ("store","promo","support","packs","hub","digital-gift-ideas","wishlist","vendor","oauth","login","registration","checkout","user","account","help","about","terms","privacy","careers","affiliate","sell","top-up","mobile-recharge","esim","giveaway","rewards","leaderboard","news","search","all"): 
            return False
        return True
    prods = [u for u in urls if is_product(u)]
    print("product-like:", len(prods))
    for u in prods[:30]:
        print("  ", u)
