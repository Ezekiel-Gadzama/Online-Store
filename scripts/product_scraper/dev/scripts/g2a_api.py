import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\g2a_sample.html", encoding="utf-8").read()
for pat in [r'graphql', r'/api/[a-z0-9./_-]+', r'search/api[a-z0-9./_-]*', r'suggestions?', r'"https://[a-z0-9./_-]*g2a[a-z0-9./_-]*api[a-z0-9./_-]*"']:
    hits = list(dict.fromkeys(re.findall(pat, h, re.I)))
    if hits:
        print(f"{pat}: {hits[:8]}")
