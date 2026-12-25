import sys, io, json, glob
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import crossref

# find Elden Ring product
for f in glob.glob(r"C:\Users\ezeki\PycharmProjects\Online Store\products\**\product.json", recursive=True):
    d = json.load(open(f, encoding="utf-8"))
    if "Elden Ring" in d.get("name", "") and "EMEA" in d.get("name", ""):
        links = crossref.crossref_product(d)
        gg = [l for l in links if l["store"] == "GG.deals"]
        print("total links:", len(links), "| GG.deals links:", len(gg))
        for l in gg:
            print("  GG:", l["name"][:40], l["price_rub"], l["url"])
        break
