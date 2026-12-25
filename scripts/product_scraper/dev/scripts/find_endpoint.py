import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
data = open(d + r"\data.js", encoding="utf-8").read()

print("=== URI / endpoint context (data bundle) ===")
for m in re.finditer(r'uri', data):
    s = max(0, m.start()-120)
    print(data[s:m.end()+160])
    print("---")
    if m.start() > 60000:
        break
