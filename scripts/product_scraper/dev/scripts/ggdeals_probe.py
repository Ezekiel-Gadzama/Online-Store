import urllib.request, ssl, re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36", "Accept": "application/json"}

def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        return r.status, r.read().decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", repr(e)[:120]

# gg.deals API candidates
for name, url in [
    ("api_search", "https://api.gg.deals/api/v1/games/search?title=GTA+V"),
    ("api_games", "https://api.gg.deals/api/v1/games?title=GTA+V"),
    ("site_search", "https://gg.deals/games/?title=GTA+V"),
    ("site_gta", "https://gg.deals/game/grand-theft-auto-v/"),
]:
    st, b = get(url)
    print(f"[{name}] {st} | len={len(b) if isinstance(b,str) else 0} | {b[:120] if isinstance(b,str) else b}")
