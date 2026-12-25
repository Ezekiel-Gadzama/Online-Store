import urllib.request, urllib.parse, ssl, re, json, sys
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    return r.read()

def via_ao(path):
    return fetch("https://api.allorigins.win/raw?url=" + urllib.parse.quote("https://www.eneba.com" + path, safe=""))

outdir = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"

detail_path = "/xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-united-states"
html = via_ao(detail_path).decode("utf-8", "ignore")
open(outdir + r"\sample_detail.html", "w", encoding="utf-8").write(html)
print("detail len:", len(html))

# __NEXT_DATA__ or embedded JSON
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
print("NEXT_DATA:", bool(m))
if m:
    data = m.group(1)
    print("NEXT_DATA len:", len(data))
    open(outdir + r"\sample_nextdata.json", "w", encoding="utf-8").write(data)
    try:
        j = json.loads(data)
        print("NEXT_DATA keys:", list(j.keys()))
        # try to find product
        print(json.dumps(j, ensure_ascii=False)[:2000])
    except Exception as e:
        print("parse err", e)

# og tags
for tag in ["og:title","og:description","og:image","og:url","og:type"]:
    mm = re.search(r'property="%s"\s+content="([^"]*)"' % re.escape(tag), html)
    if mm:
        print(tag, "=", mm.group(1)[:200])

# title
mt = re.search(r"<title>(.*?)</title>", html, re.S)
print("TITLE:", mt.group(1).strip() if mt else None)

# look for JSON-LD
for mm in re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
    print("JSONLD:", mm.group(1)[:500])
