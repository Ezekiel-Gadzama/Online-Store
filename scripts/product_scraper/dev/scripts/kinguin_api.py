import re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\kinguin_sample.html", encoding="utf-8").read()
print("len", len(h))
# find API endpoints / config
for pat in [r'https?://[a-z0-9./_\-]*api[a-z0-9./_\-]*', r'api\.kinguin[a-z0-9./_\-]*', r'/services/library/api[^"\']*',
            r'graphql', r'search[^"\']*api[^"\']*', r'"apiUrl"', r'"baseUrl"']:
    hits = list(dict.fromkeys(re.findall(pat, h, re.I)))
    if hits:
        print(f"{pat}: {hits[:8]}")

# JSON-LD item list — check if products have price + url
for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
    j = json.loads(m.group(1))
    if j.get("@type") == "ItemList":
        items = j.get("itemListElement", [])
        if items:
            first = items[0].get("item", {})
            print("\nItemList first item:", json.dumps(first, ensure_ascii=False)[:400])
            break
