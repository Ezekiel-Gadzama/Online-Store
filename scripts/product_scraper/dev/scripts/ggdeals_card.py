import re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\ggdeals_search.html", encoding="utf-8").read()
# find game result cards
for pat in [r'class="[^"]*(?:game-card|game-list-item|search-result|games-list)[^"]*"',
            r'href="/game/[a-z0-9\-]+/"']:
    hits = re.findall(pat, h)
    print(pat[:45], "->", len(hits), list(dict.fromkeys(hits))[:5])
# dump context around a game link (result card)
i = h.find('href="/game/grand-theft-auto-v/"')
if i >= 0:
    print("\nCARD ctx:", re.sub(r"\s+", " ", h[i-400:i+500])[:800])
