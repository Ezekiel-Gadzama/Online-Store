import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ef_home.html", encoding="utf-8").read()
for pat in ["algoliasearch", "instantsearch", "searchClient", "indexName", "ALGOLIA_APP", "apiKey", "X-Algolia"]:
    for m in re.finditer(re.escape(pat), h, re.I):
        s = max(0, m.start()-80)
        print(f"[{pat}] ...{re.sub(chr(10),' ',h[s:m.end()+120])[:190]}")
        break
# js bundle urls
bundles = set(re.findall(r'src="([^"]+\.js)"', h))
alg_js = [b for b in bundles if 'algolia' in b.lower() or 'search' in b.lower() or 'instant' in b.lower()]
print("\nsearch-related JS:", alg_js)
print("total JS bundles:", len(bundles))
