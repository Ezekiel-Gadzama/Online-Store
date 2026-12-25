import re, io, sys, urllib.request, ssl, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ef_home.html", encoding="utf-8").read()
m = re.search(r'window\.SearchConfig\s*=\s*(\{[^}]*\})', h)
print("SearchConfig:", m.group(1) if m else "not found")
if m:
    cfg = json.loads(m.group(1).replace("'", '"'))
    host = cfg.get("meiliHost")
    key = cfg.get("meiliKey")
    index = cfg.get("indexName")
    print("host:", host, "| index:", index, "| key:", key)
    # Meilisearch search API
    ctx = ssl._create_unverified_context()
    url = f"{host}/indexes/{index}/search?q=GTA+V&limit=10"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Authorization": f"Bearer {key}"})
    try:
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        j = json.loads(b)
        hits = j.get("hits", [])
        print("hits:", len(hits))
        for p in hits[:8]:
            print("   ", p.get("name") or p.get("title") or list(p.keys())[:5], "|", p.get("price"))
    except Exception as e:
        print("ERR", repr(e)[:150])
