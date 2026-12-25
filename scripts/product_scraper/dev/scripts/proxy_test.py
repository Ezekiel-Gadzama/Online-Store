import urllib.request, urllib.parse, ssl, re
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, timeout=35):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        return r.status, r.read()
    except Exception as e:
        return "ERR", repr(e)[:120]

target = "https://www.eneba.com/store/games"
enc = urllib.parse.quote(target, safe="")

proxies = {
    "allorigins_raw": f"https://api.allorigins.win/raw?url={enc}",
    "allorigins_get": f"https://api.allorigins.win/get?url={enc}",
    "codetabs": f"https://api.codetabs.com/v1/proxy?quest={enc}",
    "gtranslate": f"https://translate.google.com/translate?sl=auto&tl=en&u={enc}",
    "googleusercontent": f"https://translate.googleusercontent.com/translate_c?depth=1&rurl=translate.google.com&sl=auto&tl=en&u={enc}",
    "whateverorigin": f"https://whateverorigin.org/get?url={enc}",
}

for name, url in proxies.items():
    status, body = get(url)
    if status == "ERR":
        print(f"[{name}] ERR {body}")
        continue
    text = body.decode("utf-8", "ignore") if isinstance(body, bytes) else str(body)
    t = re.search(r"<title[^>]*>(.*?)</title>", text, re.S)
    title = t.group(1).strip()[:60] if t else "(no title)"
    has_prod = ("eneba.com/" in text) and ("blocked" not in title.lower())
    print(f"[{name}] status={status} len={len(text)} title={title!r} has_products={has_prod}")
