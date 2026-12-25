import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
t = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\main.js", encoding="utf-8").read()
for m in re.finditer(r'graphql\.eneba\.com', t):
    s = max(0, m.start()-350)
    print("========== context ==========")
    print(t[s:m.end()+350])
    print()
