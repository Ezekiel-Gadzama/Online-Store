import urllib.request, ssl, json, io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

# 1) direct GET to graphql.eneba.com
try:
    req = urllib.request.Request("https://graphql.eneba.com/graphql/", headers=UA)
    r = urllib.request.urlopen(req, timeout=20, context=ctx)
    print("GET graphql.eneba.com:", r.status, r.read(200)[:200])
except Exception as e:
    print("GET graphql.eneba.com ERR:", repr(e)[:200])

# 2) POST a minimal query
def post_gql(query, variables=None, opname=None, timeout=25):
    body = {"query": query}
    if variables is not None:
        body["variables"] = variables
    if opname:
        body["operationName"] = opname
    data = json.dumps(body).encode()
    req = urllib.request.Request("https://graphql.eneba.com/graphql/", data=data,
        headers={**UA, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        return r.status, r.read()
    except Exception as e:
        return "ERR", repr(e)[:200]

intro = '{"query": "{ __typename }"}'
st, b = post_gql("{ __typename }", None, None)
print("POST minimal:", st, (b[:300] if isinstance(b, bytes) else b))
