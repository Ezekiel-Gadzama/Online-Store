import urllib.request, ssl, json, io, sys, re, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, timeout=90):
    req = urllib.request.Request(url, headers=UA)
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    return r.status, r.read()

# try sitemap index first (small) via allorigins
def ao_get(url, timeout=60):
    enc = urllib.parse.quote(url, safe="")
    req = urllib.request.Request("https://api.allorigins.win/get?url=" + enc, headers={**UA, "Accept": "application/json"})
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    j = json.loads(r.read().decode("utf-8", "ignore"))
    return j.get("contents", "")

import urllib.parse
print("=== sitemap index via allorigins ===")
try:
    c = ao_get("https://www.eneba.com/sitemap.xml")
    print("len", len(c))
    print(c[:2000])
except Exception as e:
    print("sitemap ERR", repr(e)[:200])

print("\n=== CDX retry ===")
for attempt in range(2):
    try:
        st, b = get("http://web.archive.org/cdx/search/cdx?url=eneba.com&matchType=domain&output=json&fl=original&collapse=urlkey&limit=500&filter=statuscode:200")
        print("CDX", st, "len", len(b))
        print(b[:1000])
        break
    except Exception as e:
        print("CDX ERR", repr(e)[:200])
        time.sleep(5)
