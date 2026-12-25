import urllib.request, urllib.parse, ssl, re, json, base64, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def ao_get(url, timeout=90):
    req = urllib.request.Request(f"https://api.allorigins.win/get?url=" + urllib.parse.quote(url, safe=""), headers=UA)
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    j = json.loads(r.read().decode("utf-8","ignore"))
    c = j.get("contents","")
    if not isinstance(c, str):
        return ""
    # try base64 if it looks like it, else use raw
    if re.fullmatch(r"[A-Za-z0-9+/=\s]+", c[:200]):
        try:
            c = base64.b64decode(c).decode("utf-8","ignore")
        except Exception:
            pass
    return c

target = "https://www.eneba.com/xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-united-states"
txt = ao_get(target)
print("len", len(txt))
t = re.search(r"<title[^>]*>(.*?)</title>", txt, re.S)
print("title:", (t.group(1).strip()[:100] if t else None))
open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\sample_detail.html","w",encoding="utf-8").write(txt)

# quick structure probes
for pat, name in [
    (r'"region"\s*:\s*"([^"]*)"', "region"),
    (r'"platform"\s*:\s*"([^"]*)"', "platform"),
    (r'__NEXT_DATA__', "next_data"),
    (r'"offers"', "offers_key"),
    (r'application/ld\+json', "jsonld"),
]:
    m = re.findall(pat, txt)
    print(name, "->", len(m), (m[:3] if m else ""))

# look for price patterns in USD
prices = re.findall(r'"price"\s*:\s*"?([\d.]+)', txt)
print("price fields:", prices[:20])
# og:image
m = re.search(r'property="og:image"\s+content="([^"]*)"', txt)
print("og:image:", m.group(1)[:160] if m else None)
