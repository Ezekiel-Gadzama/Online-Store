import urllib.request, ssl, json, io, sys, re, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        b = r.read()
        return r.status, b, r.headers.get("Content-Type", "")
    except Exception as e:
        return "ERR", repr(e)[:150], ""

q = "GTA V"
tests = {
    "steam_api": f"https://store.steampowered.com/api/storesearch/?term={urllib.parse.quote(q)}&cc=us&l=en",
    "g2a_search": f"https://www.g2a.com/search?query={urllib.parse.quote(q)}",
    "kinguin_search": f"https://www.kinguin.net/search?phrase={urllib.parse.quote(q)}",
    "gamivo_search": f"https://www.gamivo.com/search?query={urllib.parse.quote(q)}",
    "k4g_search": f"https://www.k4g.com/search?query={urllib.parse.quote(q)}",
    "royalcdkeys_search": f"https://royalcdkeys.com/search?query={urllib.parse.quote(q)}",
}
import urllib.parse
for name, url in tests.items():
    st, body, ct = get(url)
    if st == "ERR":
        print(f"[{name}] {body}")
        continue
    text = body.decode("utf-8", "ignore") if isinstance(body, bytes) else str(body)
    print(f"[{name}] {st} | {ct} | len={len(text)}")
    # quick signals
    t = re.search(r"<title[^>]*>(.*?)</title>", text, re.S)
    print(f"    title: {(t.group(1).strip()[:70] if t else None)}")
    if name == "steam_api":
        try:
            j = json.loads(text)
            print(f"    items: {len(j.get('items', []))} | sample: {[i['name'] for i in j.get('items', [])[:3]]}")
        except Exception as e:
            print("    json err", e)
    time.sleep(1)
