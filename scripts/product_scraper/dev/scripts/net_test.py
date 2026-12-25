import urllib.request, urllib.parse, ssl
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        b = r.read(400)
        ct = r.headers.get("Content-Type", "")
        return f"{r.status} | {ct} | {b[:90]!r}"
    except Exception as e:
        return "ERR " + repr(e)[:160]

print("AO_LIST:", get("https://api.allorigins.win/raw?url=" + urllib.parse.quote("https://www.eneba.com/store/games", safe="")))
img = "https://imgproxy.eneba.games/Ofk4bgXSrxgd_BQCO701yNQXIYIx5A0Ai02hVWimMyo/rs:fit:300/ar:1/czM6Ly9wcm9kdWN0/cy5lbmViYS5nYW1l/cy9wcm9kdWN0cy90/aGp4emJWbXpoN0du/T1FPcWVtU2N0ekho/Vmo4VWkzTEh4SEVB/SDN4MFljLmpwZw"
print("IMG_DIRECT:", get(img))
print("STATIC_DIRECT:", get("https://static.eneba.games/branding/v2/logoFull.svg"))
print("IMG_VIA_AO:", get("https://api.allorigins.win/raw?url=" + urllib.parse.quote(img, safe="")))
print("CDN_IMG_DIRECT2:", get("https://products.eneba.games/products/thjxzjVZvzh7GnOQqemSctzhHjVj8Ui3LHxHEAHS3x0Yc.jpg"))
