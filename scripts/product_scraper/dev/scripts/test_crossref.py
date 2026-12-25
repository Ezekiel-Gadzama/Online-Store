import sys, io, json, glob
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import crossref  # this re-wraps stdout internally

files = sorted(glob.glob(r"C:\Users\ezeki\PycharmProjects\Online Store\products\**\product.json", recursive=True))[:3]
for f in files:
    d = json.load(open(f, encoding="utf-8"))
    links = crossref.crossref_product(d)
    print(d["name"][:45], "->", json.dumps(links, ensure_ascii=False))
