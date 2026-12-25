import sys, io
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import crossref
r = crossref._ggdeals_search("Elden Ring")
print("results:", len(r))
for x in r:
    print("  ", x["name"][:40], x["price_rub"], x["url"])
