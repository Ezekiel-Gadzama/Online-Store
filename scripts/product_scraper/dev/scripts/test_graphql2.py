import urllib.request, ssl, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
ctx = ssl._create_unverified_context()

GQL = "https://graphql.eneba.com/graphql/"
XVERSION = "20261204-123957"

def post(query, variables=None, opname=None, timeout=40):
    body = {"query": query}
    if variables is not None:
        body["variables"] = variables
    if opname:
        body["operationName"] = opname
    data = json.dumps(body).encode()
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "x-version": XVERSION,
        "Origin": "https://www.eneba.com",
        "Referer": "https://www.eneba.com/",
    }
    req = urllib.request.Request(GQL, data=data, headers=headers)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
        return r.status, r.read().decode("utf-8", "ignore")
    except Exception as e:
        return "ERR", repr(e)[:250]

# 1) minimal
print("== minimal ==")
st, b = post("{ __typename }")
print(st, b[:300])

# 2) introspection (types count)
print("== introspection ==")
iq = "{ __schema { queryType { name } mutationType { name } } }"
st, b = post(iq)
print(st, b[:500])

# 3) product query (self-contained)
print("== product ==")
pq = """query P($slug: String!, $currency: AvailableCurrencyType) {
  product(slug: $slug, preferredMerchantSlug: null) {
    slug
    name
    description
    regions
    drm { name }
    type { value }
    category { name }
    preferredAuction { price(currency: $currency) { amount currency } }
    auctions(first: 1) { edges { node { id price(currency: $currency) { amount currency } } } }
  }
}"""
st, b = post(pq, {"slug": "xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-united-states", "currency": "USD"}, "P")
print(st, b[:1500])
