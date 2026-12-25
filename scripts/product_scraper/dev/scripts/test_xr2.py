import sys, io, json, glob
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import crossref

# find a GTA V product
target = None
for f in glob.glob(r"C:\Users\ezeki\PycharmProjects\Online Store\products\GTA\**\product.json", recursive=True):
    d = json.load(open(f, encoding="utf-8"))
    if "Grand Theft Auto V" in d.get("name", "") and "Steam" in d.get("name", ""):
        target = (f, d)
        break
if not target:
    for f in glob.glob(r"C:\Users\ezeki\PycharmProjects\Online Store\products\**\product.json", recursive=True):
        d = json.load(open(f, encoding="utf-8"))
        if "Elden Ring" in d.get("name", ""):
            target = (f, d)
            break

f, d = target
print("PRODUCT:", d["name"], "| eneba $", d.get("eneba_price_usd"))
links = crossref.crossref_product(d)
for l in links:
    print(f"  {l['store']:12s} {l['name'][:40]:42s} {l['price_rub']:>10} RUB  ({l.get('price_native')} {l.get('currency')})")
