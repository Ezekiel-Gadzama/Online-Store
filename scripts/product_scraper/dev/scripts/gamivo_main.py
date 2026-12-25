import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
# find the main.js URL from the html
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_sample.html", encoding="utf-8").read()
main_js = None
for m in re.finditer(r'src="([^"]*main\.[^"]+\.js)"', h):
    main_js = m.group(1)
print("main.js:", main_js)
if main_js:
    url = "https://www.gamivo.com" + main_js if main_js.startswith("/") else main_js
    req = urllib.request.Request(url, headers=UA)
    data = urllib.request.urlopen(req, timeout=30, context=ctx).read().decode("utf-8", "ignore")
    open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\gamivo_main.js", "w", encoding="utf-8").write(data)
    print("len", len(data))
    # find search-related API paths with context
    for pat in [r'["\'](/api/[a-z0-9/_-]*(?:search|product|catalog|offer)[a-z0-9/_-]*)["\']', r'search[a-z0-9/_-]*']:
        for m in re.finditer(pat, data, re.I):
            s = max(0, m.start()-60)
            seg = data[s:m.end()+80]
            if 'api' in seg.lower() or 'search' in seg.lower():
                print("  ...", seg.replace("\n", " ")[:150])
