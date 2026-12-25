import urllib.request, ssl, re, io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def check(name, url):
    try:
        req = urllib.request.Request(url, headers=UA)
        r = urllib.request.urlopen(req, timeout=30, context=ctx)
        h = r.read().decode("utf-8", "ignore")
        # look for embedded product JSON / prices
        has_price = bool(re.search(r'(\$|€|£|₽)\s?\d+[.,]?\d*', h))
        has_gta = "GTA" in h or "Grand Theft" in h
        prods = len(re.findall(r'"(?:name|title)"\s*:\s*"[^"]{3,60}"', h))
        print(f"[{name}] len={len(h)} has_price={has_price} has_gta={has_gta} name/title-fields={prods}")
        open(rf"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\{name}_sample.html", "w", encoding="utf-8").write(h)
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:100]}")

check("rockstar", "https://store.rockstargames.com/en/search?q=GTA+V")
check("driffle", "https://www.driffle.com/search?q=GTA+V")
