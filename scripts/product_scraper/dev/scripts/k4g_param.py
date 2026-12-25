import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for param in ["q", "query", "keyword", "phrase", "name", "title"]:
    url = f"https://www.k4g.com/store/games?{param}=GTA+V"
    h = chrome_fetch(url, virtual_time_ms=20000, timeout=60)
    # count GTA V product mentions (excluding nav)
    gta_names = len(re.findall(r'[Gg]rand\s+[Tt]heft\s+[Aa]uto\s+V\b', h))
    prices = len(re.findall(r'[\d]+[.,]\d{2}\s*(?:€|\$|£)', h))
    print(f"{param}: GTA-V-mentions={gta_names} prices={prices}")
