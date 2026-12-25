import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ggdeals_search.html", encoding="utf-8").read()
i = h.find('href="/game/grand-theft-auto-v/"')
# dump the card body (name + price) after the image link
seg = h[i:i+2500]
# find name + price in the card
name = re.search(r'<a[^>]+class="[^"]*name[^"]*"[^>]*>([^<]+)</a>', seg) or re.search(r'game-info-title[^>]*>([^<]+)<', seg) or re.search(r'<h[1-4][^>]*>([^<]+)</h[1-4]>', seg)
price = re.search(r'([\d]+[.,]\d{2})\s*(?:€|\$|£)', seg)
print("name:", name.group(1).strip() if name else "?")
print("price:", price.group(0) if price else "?")
# show a chunk with the name+price area
m = re.search(r'grand-theft-auto-v', seg)
print("\n--- card tail (after image) ---")
print(re.sub(r"\s+", " ", seg[800:1800])[:900])
