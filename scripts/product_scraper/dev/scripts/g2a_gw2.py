import re, io, sys, urllib.request, ssl
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0"}
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\g2a_sample.html", encoding="utf-8").read()
bundles = set(re.findall(r'src="([^"]+\.js)"', h))
found = {}
for b in sorted(bundles):
    url = "https://www.g2a.com" + b if b.startswith("/") else b
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=25, context=ctx)
        data = r.read().decode("utf-8", "ignore")
    except Exception:
        continue
    # find gateway/graphql endpoint with full context
    for m in re.finditer(r'(gateway|graphql)[a-z0-9./_-]*', data, re.I):
        key = m.group(0)
        if key not in found:
            s = max(0, m.start()-80)
            found[key] = (data[s:m.end()+120].replace("\n", " "), b)
for k, (ctx_txt, b) in list(found.items())[:15]:
    print(f"== {k} ({b.split('/')[-1][:24]}) ==\n   {ctx_txt[:180]}\n")
