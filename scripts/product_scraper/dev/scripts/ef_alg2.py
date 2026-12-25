import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ef_home.html", encoding="utf-8").read()
for appid in ["CPIR4KRC77", "U5SPBHIM80", "JPG3K4S2E0"]:
    for m in re.finditer(re.escape(appid), h):
        s = max(0, m.start()-120)
        print(f"[{appid}] ...{re.sub(chr(10),' ',h[s:m.end()+160])[:260]}")
        print()
