import io, sys, json, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import enet

# Try to fetch a listing page and inspect its Apollo state for products
url = "https://www.eneba.com/store/games"
try:
    html = enet.ao_get(url, timeout=180, tries=2)
    print("listing html len:", len(html))
    apollo = enet.extract_apollo(html)
    if apollo:
        print("apollo keys:", len(apollo))
        prods = enet.find_products_in_apollo(apollo)
        print("products in apollo:", len(prods))
        for slug, p in list(prods.items())[:10]:
            name = p.get("name")
            price = None
            pa = p.get("preferredAuction") or {}
            if isinstance(pa, dict) and "__ref" in pa:
                ref = pa["__ref"]
                auc = apollo.get(ref, {})
                pr = auc.get('price({"currency":"USD"})') or {}
                price = pr.get("amount")
            print("  -", name, "| price", price, "|", slug)
    else:
        # fallback: regex for product links + From price
        links = re.findall(r'href="/([a-z0-9][a-z0-9-]{10,})"', html)
        print("regex slugs:", len(set(links)))
        for s in list(dict.fromkeys(links))[:10]:
            print("  slug:", s)
except Exception as e:
    print("ERR", repr(e))
