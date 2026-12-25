import re, io, sys, glob, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"

for fn in glob.glob(d + r"\*.js"):
    data = open(fn, encoding="utf-8", errors="ignore").read()
    name = os.path.basename(fn)
    # find http(s) URLs
    urls = set(re.findall(r'https?://[a-zA-Z0-9./_\-]+', data))
    interesting = [u for u in urls if 'eneba' in u or 'graphql' in u or 'api' in u]
    if interesting:
        print(f"=== {name} ===")
        for u in sorted(interesting):
            print("   ", u)
    # graphql endpoint path patterns
    for m in re.finditer(r'["\'`]([^"\'`]*graphql[^"\'`]*)["\'`]', data, re.I):
        print(f"  [{name}] GQL_PATH:", m.group(1)[:150])
