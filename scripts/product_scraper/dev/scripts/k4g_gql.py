import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json", "Accept": "application/json"}

def post(name, url, body):
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=UA, method="POST")
        r = urllib.request.urlopen(req, timeout=20, context=ctx)
        b = r.read().decode("utf-8", "ignore")
        print(f"[{name}] {r.status} | {b[:250]}")
    except Exception as e:
        print(f"[{name}] ERR {repr(e)[:130]}")

post("introspect", "https://www.k4g.com/api/graphql/operation",
     {"query": "{ __typename }"})
