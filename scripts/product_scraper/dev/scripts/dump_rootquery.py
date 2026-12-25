import json, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
j = json.load(open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\apollo_state.json", encoding="utf-8"))
rq = j.get("ROOT_QUERY", {})
print("ROOT_QUERY keys:")
for k in rq.keys():
    print("  ", k[:200])

# find how Product references auctions
prod = None
for k, v in j.items():
    if k.startswith("Product::"):
        prod = v
print("\nProduct keys:")
for k in prod.keys():
    print("  ", k)
# print any field that references auctions
for k, v in prod.items():
    if isinstance(v, list):
        for item in v:
            if isinstance(item, dict) and "__ref" in item and "Auction" in str(item["__ref"]):
                print("AUCTION REF in", k, "->", item["__ref"])
    if isinstance(v, dict) and "__ref" in v and "Auction" in str(v["__ref"]):
        print("AUCTION REF in", k, "->", v["__ref"])

# search HTML for graphql endpoint
txt = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\sample_detail.html", encoding="utf-8").read()
for pat in ["graphql", "/api/", "api.eneba", "eneba.com/api", "endpoint", "https://www.eneba.com/graphql"]:
    hits = [m.start() for m in re.finditer(re.escape(pat), txt)]
    print(f"\n{pat!r} hits:", hits[:10])
