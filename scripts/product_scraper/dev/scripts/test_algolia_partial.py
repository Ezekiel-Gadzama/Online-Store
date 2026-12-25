import http.client, ssl, urllib.parse, re, io, sys, json, base64
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()

target = "https://www.eneba.com/store/games"
enc = urllib.parse.quote(target, safe="")
path = "/get?url=" + enc

conn = http.client.HTTPSConnection("api.allorigins.win", timeout=120, context=ctx)
conn.request("GET", path, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
resp = conn.getresponse()
chunks = []
try:
    while True:
        c = resp.read(16384)
        if not c:
            break
        chunks.append(c)
except Exception as e:
    print("read interrupt:", repr(e)[:100])
raw = b"".join(chunks)
print("bytes:", len(raw), "status", resp.status)

contents = ""
try:
    j = json.loads(raw.decode("utf-8", "ignore"))
    contents = j.get("contents", "")
    if re.fullmatch(r"[A-Za-z0-9+/=\s]*", contents[:400]) and len(contents) > 500:
        contents = base64.b64decode(contents).decode("utf-8", "ignore")
except Exception as e:
    print("decode fail", repr(e)[:100])

print("contents len:", len(contents))
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\listing_partial.html", "w", encoding="utf-8").write(contents)

# search for algolia credentials in whatever we got
for pat in ["algolia", "ALGOLIA", "appId", "apiKey", "applicationID", "APPLICATION_ID", "searchClient", "indexName", "x-algolia"]:
    hits = [m.start() for m in re.finditer(re.escape(pat), contents)]
    if hits:
        print(f"\n{pat!r} hits: {len(hits)}")
        for h in hits[:3]:
            print("   ...", contents[max(0,h-80):h+120].replace("\n", " ")[:200])
