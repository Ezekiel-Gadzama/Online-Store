import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
t = open(d + r"\search.js", encoding="utf-8").read()
# find client instantiation
for m in re.finditer(r'algoliasearch\s*\(\s*["\']([^"\']+)["\']\s*,\s*["\']([^"\']+)["\']', t):
    print("ALGOLIASEARCH appId=", m.group(1), "key=", m.group(2)[:40], "at", m.start())
    s = max(0, m.start()-200)
    print(t[s:m.end()+300].replace("\n", " "))
    print("-----")

# find index names (short strings assigned, likely 'indexName' or initIndex)
for m in re.finditer(r'(?:initIndex|indexName)\s*[:(]\s*["\']([^"\']+)["\']', t):
    print("INDEX:", m.group(1), "at", m.start())

# find all 10-11 char uppercase alnum quoted strings (potential appId)
appids = set(re.findall(r'["\']([A-Z0-9]{10,11})["\']', t))
print("candidate appIds:", appids)
# 32-char hex keys
keys = set(re.findall(r'["\']([a-f0-9]{32})["\']', t, re.I))
print("candidate 32-hex keys:", list(keys)[:10])
