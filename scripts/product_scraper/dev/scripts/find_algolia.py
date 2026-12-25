import re, io, sys, glob, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
for fn in glob.glob(d + r"\*.js"):
    data = open(fn, encoding="utf-8", errors="ignore").read()
    name = os.path.basename(fn)
    # algolia-related identifiers
    hits = set()
    for pat in ["algolia", "ALGOLIA", "appId", "app_id", "apiKey", "api_key", "indexName", "index_name", "searchOnly", "X-Algolia", "algoliasearch"]:
        if pat.lower() in data.lower():
            hits.add(pat)
    if hits:
        print(f"=== {name}: {sorted(hits)} ===")
    # extract 40-hex app ids and 32-char keys near algolia
    for m in re.finditer(r'(algoliasearch|algolia)[^A-Za-z0-9]{0,20}([A-Z0-9]{8,16})', data):
        pass
    # look for quoted ids like "XXXX" near 'algolia'
    for m in re.finditer(r'["\']([A-Z0-9]{10,16})["\'][\s,)]*', data):
        seg = data[max(0,m.start()-40):m.end()]
        if 'algolia' in seg.lower() or 'index' in seg.lower() or 'search' in seg.lower():
            print("   ctx:", seg[:120].replace("\n"," "))
