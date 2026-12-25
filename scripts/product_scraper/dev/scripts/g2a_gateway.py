import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\g2a_sample.html", encoding="utf-8").read()
for pat in ["gateway", "graphql", "g2a.com/gateway", "api.g2a"]:
    for m in re.finditer(re.escape(pat), h, re.I):
        s = max(0, m.start()-100)
        seg = re.sub(r"\s+", " ", h[s:m.end()+160])
        print(f"[{pat}] ...{seg[:220]}")
        break
