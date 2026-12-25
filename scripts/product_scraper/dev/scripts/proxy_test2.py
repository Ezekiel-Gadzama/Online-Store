import urllib.request, urllib.parse, ssl, re, json, time, base64
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        return r.status, r.read()
    except Exception as e:
        return "ERR", repr(e)[:140]

target = "https://www.eneba.com/store/games"
enc = urllib.parse.quote(target, safe="")

def check(name, url, get_is_json=False):
    ok = False
    detail = ""
    for attempt in range(3):
        st, body = get(url)
        if st == "ERR":
            detail = f"attempt{attempt+1} ERR {body}"
            time.sleep(2)
            continue
        if get_is_json:
            try:
                j = json.loads(body.decode("utf-8","ignore"))
                content = j.get("contents","")
                if isinstance(content, str) and content:
                    b = base64.b64decode(content)
                    txt = b.decode("utf-8","ignore")
                else:
                    txt = ""
            except Exception as e:
                detail = f"json-decode-fail {e}"
                time.sleep(2)
                continue
        else:
            txt = body.decode("utf-8","ignore")
        t = re.search(r"<title[^>]*>(.*?)</title>", txt, re.S)
        title = t.group(1).strip()[:50] if t else "(none)"
        blocked = ("blocked" in title.lower()) or ("Слава Україні" in txt)
        has_prod = ("eneba.com/" in txt) and (not blocked)
        detail = f"title={title!r} len={len(txt)} products={has_prod}"
        if has_prod:
            ok = True
            break
        time.sleep(2)
    print(f"[{name}] {'OK ' if ok else 'FAIL'} {detail}")

check("allorigins_raw", f"https://api.allorigins.win/raw?url={enc}")
check("allorigins_get", f"https://api.allorigins.win/get?url={enc}", get_is_json=True)
check("codetabs", f"https://api.codetabs.com/v1/proxy?quest={enc}")
check("corsproxy_org", f"https://corsproxy.org/?url={enc}")
check("cors_lol", f"https://api.cors.lol/?url={enc}")
check("allorigins_raw_www", f"https://api.allorigins.win/raw?url={enc}&disableCache=true")
