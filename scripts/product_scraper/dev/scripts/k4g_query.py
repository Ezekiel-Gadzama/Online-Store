import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
# find the _app bundle URL from the homepage
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\k4g_home.html", encoding="utf-8").read()
bundle = None
for m in re.finditer(r'src="([^"]*_app[^"]+\.js)"', h):
    bundle = m.group(1)
print("app bundle:", bundle)
if bundle:
    url = bundle if bundle.startswith("http") else "https://www.k4g.com" + bundle
    req = urllib.request.Request(url, headers=UA)
    data = urllib.request.urlopen(req, timeout=30, context=ctx).read().decode("utf-8", "ignore")
    open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\k4g_app.js", "w", encoding="utf-8").write(data)
    print("len", len(data))
    # find graphql query strings (search/products)
    for m in re.finditer(r'query\s+\w+[^`"]{0,300}', data):
        seg = m.group(0)
        if 'search' in seg.lower() or 'product' in seg.lower() or 'offer' in seg.lower():
            print("GQL:", seg[:300])
            print()
    # find operation names near /api/graphql/operation
    for m in re.finditer(r'/api/graphql/operation', data):
        s = max(0, m.start()-200)
        print("OP ctx:", data[s:m.end()+150].replace("\n", " ")[:300])
        break
