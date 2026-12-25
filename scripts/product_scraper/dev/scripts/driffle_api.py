import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\driffle_headless.html", encoding="utf-8").read()

# API endpoints / search config
for pat in [r'https?://[a-z0-9./_\-]*api[a-z0-9./_\-]*', r'"/api/[a-z0-9./_\-]+"', r'graphql', r'algolia', r'meilisearch', r'productSearch']:
    hits = list(dict.fromkeys(re.findall(pat, h, re.I)))
    if hits:
        print(f"{pat}: {hits[:6]}")

# __NEXT_DATA__ productSearch
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
if m:
    j = json.loads(m.group(1))
    rp = j.get("props", {}).get("pageProps", {}).get("reduxInitialState", {})
    lister = rp.get("lister", {})
    ps = lister.get("productSearch")
    print("productSearch:", json.dumps(ps, ensure_ascii=False)[:400])
