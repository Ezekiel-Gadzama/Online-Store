import json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
j = json.load(open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\apollo_state.json", encoding="utf-8"))

def dump(key, limit=4000):
    print(f"\n================ {key} ================")
    print(json.dumps(j.get(key), ensure_ascii=False, indent=1)[:limit])

for k in j.keys():
    if k.startswith("Product::"):
        dump(k, 6000)
    if k.startswith("Auction::"):
        dump(k, 2500)
