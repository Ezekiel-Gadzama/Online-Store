import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\loaded_search.html", encoding="utf-8").read()
# find algolia bundle + config in the page
for m in re.finditer(r'(algoliaBundle|algolia)[^"\']*\.js', h):
    print("JS:", m.group(0))
# appId / apiKey patterns in the HTML
for pat in [r'[A-Z0-9]{10}', r'[a-f0-9]{32}', r'algoliaApplicationId["\']?\s*[:=]\s*["\']?([A-Z0-9]{10})', r'algoliaApiKey["\']?\s*[:=]\s*["\']?([a-f0-9]{32})']:
    hits = list(dict.fromkeys(re.findall(pat, h)))
    if hits:
        print(pat[:30], "->", hits[:8])
# look for a magento config with algolia
for m in re.finditer(r'(?:algolia|searchConfig|applicationId|apiKey)[^,}]{0,80}', h, re.I):
    seg = m.group(0)
    if 'algolia' in seg.lower() or 'application' in seg.lower() or 'apikey' in seg.lower():
        print("CFG:", re.sub(r"\s+", " ", seg)[:120])
        break
