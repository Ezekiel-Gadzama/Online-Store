import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ggdeals_search.html", encoding="utf-8").read()
i = h.find('href="/game/grand-theft-auto-v/"')
# dump deeper into the card to find the price
print(re.sub(r"\s+", " ", h[i+1800:i+3600])[:1500])
