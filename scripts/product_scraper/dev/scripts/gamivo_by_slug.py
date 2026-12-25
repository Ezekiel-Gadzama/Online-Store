import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        return r.status, r.read().decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", repr(e)[:120]

# product by slug on backend.gamivo.com
for u in [
    "https://backend.gamivo.com/api/product/by-slug/grand-theft-auto-v-gta-5",
    "https://www.gamivo.com/api/product/by-slug/grand-theft-auto-v-gta-5",
]:
    st, b = get(u)
    print(f"[{u[:55]}] {st} | {b[:250]}")
