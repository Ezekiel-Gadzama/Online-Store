import urllib.request, ssl, json, io, sys, re, time, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      "Accept-Language": "en-US,en;q=0.9"}

def probe(name, url, timeout=25):
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        t = re.search(r"<title[^>]*>(.*?)</title>", b, re.S)
        print(f"[{name}] {r.status} | len={len(b)} | title={(t.group(1).strip()[:60] if t else None)!r}")
        return r.status, b
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:120]}")
        return None, ""

q = urllib.parse.quote("GTA V")
probe("driffle", f"https://www.driffle.com/search?q={q}")
probe("loaded", f"https://loaded.gg/search?q={q}")
probe("gameflip", f"https://gameflip.com/search?q={q}")
probe("electronicfirst", f"https://www.electronicfirst.com/search?q={q}")
probe("rockstar", f"https://store.rockstargames.com/en/search?q={q}")
probe("k4g", f"https://www.k4g.com/search/games?query={q}")
probe("k4g2", f"https://www.k4g.com/search?q={q}")
