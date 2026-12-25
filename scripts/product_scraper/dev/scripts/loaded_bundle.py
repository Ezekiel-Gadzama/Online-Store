import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
url = "https://www.loaded.com/static/version1796114071/frontend/Medialounge/cdkeys_hyva/en_GB/Hyva_AlgoliaSearch/js/internals/algoliaBundle.min.js"
try:
    req = urllib.request.Request(url, headers=UA)
    data = urllib.request.urlopen(req, timeout=30, context=ctx).read().decode("utf-8", "ignore")
except Exception as e:
    print("download ERR", repr(e)[:100]); sys.exit()
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\loaded_bundle.js", "w", encoding="utf-8").write(data)
print("len", len(data))
# find appId/key/index config
for pat in [r'applicationId["\']?\s*[:=]\s*["\']([A-Z0-9]{10})', r'apiKey["\']?\s*[:=]\s*["\']([a-f0-9]{32})',
            r'searchOnlyApiKey["\']?\s*[:=]\s*["\']([a-f0-9]{32})', r'indexName["\']?\s*[:=]\s*["\']([^"\']+)',
            r'algoliasearch\s*\(\s*["\']([A-Z0-9]{10})["\']\s*,\s*["\']([a-f0-9]{32})["\']']:
    hits = list(dict.fromkeys(re.findall(pat, data)))
    if hits:
        print(pat[:45], "->", hits[:6])
