import urllib.request, urllib.parse, ssl, re, json, base64, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, timeout=90):
    req = urllib.request.Request(url, headers=UA)
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    return r.status, r.read()

target = "https://www.eneba.com/xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-united-states"
enc = urllib.parse.quote(target, safe="")

# allorigins /get
st, body = get(f"https://api.allorigins.win/get?url={enc}")
print("status", st, "rawlen", len(body))
j = json.loads(body.decode("utf-8","ignore"))
contents = j.get("contents","")
b = base64.b64decode(contents)
txt = b.decode("utf-8","ignore")
print("decoded len", len(txt))
t = re.search(r"<title[^>]*>(.*?)</title>", txt, re.S)
print("title:", (t.group(1).strip()[:80] if t else None))
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\sample_detail.html","w",encoding="utf-8").write(txt)
print("saved sample_detail.html")
