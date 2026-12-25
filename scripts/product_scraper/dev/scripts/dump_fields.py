import json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
j = json.load(open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\apollo_state.json", encoding="utf-8"))
prod = None
for k, v in j.items():
    if k.startswith("Product::"):
        prod = v
        break

def show(key, limit=1500):
    print(f"\n===== {key} =====")
    print(json.dumps(prod.get(key), ensure_ascii=False, indent=1)[:limit])

for k in ["name", "description", "regions", "drm", "type", "category", "worksOn", "genres", "developers", "publishersCollection", "relatedUrl", "linkedProduct", "pegiRating", "releasedAt", "attributes"]:
    show(k, 900)
