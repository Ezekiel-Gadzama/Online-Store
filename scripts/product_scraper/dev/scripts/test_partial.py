import http.client, ssl, urllib.parse, re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ctx = ssl._create_unverified_context()
target = "https://www.eneba.com/store/games"
enc = urllib.parse.quote(target, safe="")
path = "/get?url=" + enc

conn = http.client.HTTPSConnection("api.allorigins.win", timeout=90, context=ctx)
conn.request("GET", path, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
resp = conn.getresponse()
print("status", resp.status, "content-length", resp.getheader("Content-Length"))
chunks = []
try:
    while True:
        chunk = resp.read(8192)
        if not chunk:
            break
        chunks.append(chunk)
except Exception as e:
    print("read interrupted:", repr(e)[:120])
raw = b"".join(chunks)
print("got bytes:", len(raw))
try:
    j = json.loads(raw.decode("utf-8","ignore"))
    contents = j.get("contents","")
except Exception as e:
    print("json parse fail", repr(e)[:120])
    contents = ""

print("contents len:", len(contents))
# is it base64?
import base64
if re.fullmatch(r"[A-Za-z0-9+/=\s]*", contents[:300]):
    try:
        contents = base64.b64decode(contents).decode("utf-8","ignore")
        print("decoded from base64, len", len(contents))
    except Exception:
        pass

# count product hrefs
hrefs = re.findall(r'href="/([a-z0-9][a-z0-9-]{8,})"', contents)
print("product-ish hrefs:", len(hrefs))
seen = list(dict.fromkeys(hrefs))
for h in seen[:30]:
    print("  /", h)
# "From $X" prices
prices = re.findall(r'From\s*\$([\d.]+)', contents)
print("From prices count:", len(prices), prices[:10])
# title
t = re.search(r"<title[^>]*>(.*?)</title>", contents, re.S)
print("title:", (t.group(1).strip()[:60] if t else None))
