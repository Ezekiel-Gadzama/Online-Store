import io, sys, re, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

def driffle_search(query):
    h = chrome_fetch("https://www.driffle.com/search?q=" + urllib.parse.quote(query),
                     virtual_time_ms=10000, timeout=45)
    out = []
    # each product card has <h4>name</h4> then a price "X,XX €" nearby; find the enclosing <a>
    # strategy: find every <h4>name</h4>, then look back for the nearest <a href>, and ahead for price
    for m in re.finditer(r'<h4[^>]*>(.*?)</h4>', h, re.S):
        name = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        if len(name) < 3:
            continue
        # price within next 600 chars
        tail = h[m.end():m.end()+700]
        pm = re.search(r'([\d]+[.,]\d{2})\s*(€|\$|£|EUR|USD|GBP)', tail)
        price = None
        cur = None
        if pm:
            price = float(pm.group(1).replace(',', '.'))
            cur = pm.group(2).replace('€', 'EUR').replace('$', 'USD').replace('£', 'GBP')
        # anchor within previous 900 chars
        pre = h[max(0, m.start()-900):m.start()]
        am = re.findall(r'<a[^>]+href="([^"]+)"', pre)
        url = am[-1] if am else None
        if url and url.startswith('/'):
            url = "https://www.driffle.com" + url
        out.append({"store": "Driffle", "name": name, "url": url,
                    "price_native": price, "currency": cur})
    return out

if __name__ == "__main__":
    for r in driffle_search("GTA V")[:10]:
        print(r["name"][:45], "|", r["price_native"], r["currency"], "|", (r["url"] or "")[:60])
