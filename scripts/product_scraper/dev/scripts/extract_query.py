import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper"
t = open(d + r"\containers-ProductEntryPage.js", encoding="utf-8").read()

# find the start of the product query (look for "query" near index 52000-53300)
i = t.find("auctions(first: 1)")
print("auctions(first:1) at", i)
# walk back to find "query" or "query "
start = i
search_back = t[:i]
# find last "query" before it
qpos = search_back.rfind("query ")
print("last 'query ' at", qpos)
# find the opening after "query " and capture a big window
window = t[qpos: i+3000]
print(window)
