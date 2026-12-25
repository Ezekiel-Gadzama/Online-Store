import urllib.request, ssl, json, io, sys, re, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

NON_PRODUCT = {
    "store", "promo", "support", "packs", "hub", "digital-gift-ideas", "wishlist", "vendor",
    "oauth", "login", "registration", "checkout", "user", "account", "help", "about", "terms",
    "privacy", "careers", "affiliate", "sell", "top-up", "mobile-recharge", "esim", "giveaway",
    "rewards", "leaderboard", "news", "search", "all", "blog", "sitemap", "robots", "us", "en",
    "ru", "de", "fr", "it", "es", "pl", "nl", "pt", "tr", "ua", "cz", "sk", "hu", "ro", "br",
    "mx", "ar", "co", "cl", "pe", "in", "jp", "kr", "cn", "tw", "hk", "sg", "au", "nz", "za",
}

def is_product_slug(slug):
    if not slug or len(slug) < 12:
        return False
    if slug in NON_PRODUCT:
        return False
    # eneba product slugs contain a region/platform/type token; keep ones with a '-' and length
    if "-" not in slug:
        return False
    return True


def query_cdx(resume_key=None, limit=500):
    base = ("http://web.archive.org/cdx/search/cdx?url=eneba.com&matchType=domain"
            "&output=json&fl=original&collapse=urlkey"
            "&filter=statuscode:200&filter=mimetype:text/html"
            "&from=2023&limit=" + str(limit))
    if resume_key:
        base += "&resumeKey=" + urllib.parse.quote(resume_key)
    req = urllib.request.Request(base, headers=UA)
    r = urllib.request.urlopen(req, timeout=120, context=ctx)
    return r.read().decode("utf-8", "ignore"), base


slugs = set()
resume = None
for page in range(6):
    try:
        txt, _ = query_cdx(resume, limit=800)
    except Exception as e:
        print(f"CDX page {page} ERR {repr(e)[:160]}")
        time.sleep(8)
        continue
    lines = txt.strip().splitlines()
    if not lines:
        break
    # header = first line; data follows
    got = 0
    for line in lines[1:]:
        m = re.search(r'"([^"]*eneba\.com/[^"]*)"', line)
        if not m:
            m = re.search(r'([a-z]+://[^"\s]*eneba\.com/[^"\s]*)', line)
        u = m.group(1) if m else None
        if not u:
            continue
        slug = u.split("eneba.com/")[-1].split("?")[0].split("#")[0]
        if is_product_slug(slug):
            slugs.add(slug)
            got += 1
    # resume key is last line's 2nd field (or a dedicated field)
    last = lines[-1]
    if len(lines) == 1:
        break
    # CDX resumeKey: appended as last field of the last line? Actually use 'resumeKey' from '&' lines
    print(f"page {page}: +{got} product slugs (total {len(slugs)})")
    if got == 0:
        break
    time.sleep(3)

out = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\state\cdx_slugs.json"
import os
os.makedirs(os.path.dirname(out), exist_ok=True)
json.dump(sorted(slugs), open(out, "w", encoding="utf-8"), ensure_ascii=False)
print("TOTAL product slugs:", len(slugs))
print("sample:", list(sorted(slugs))[:30])
