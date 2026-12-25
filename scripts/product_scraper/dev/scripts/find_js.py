import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
t = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\sample_detail.html", encoding="utf-8").read()
print("=== script srcs ===")
for m in re.finditer(r'<script[^>]+src="([^"]+)"', t):
    print(m.group(1))
print("\n=== window.* assignments ===")
for m in re.finditer(r'window\.\w+', t):
    print(m.group(0))
i = t.find("window.__")
print("\n=== window.__ context ===")
print(repr(t[i-80:i+500]))
