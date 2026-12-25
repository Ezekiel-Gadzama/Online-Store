import io, sys, re, urllib.parse
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for url in [
    "https://www.driffle.com/store?page=1&q=Elden+Ring&limit=24&worksIn=false",
    "https://www.driffle.com/fi/store?q=Elden+Ring",
    "https://www.driffle.com/store?q=Elden+Ring",
]:
    h = chrome_fetch(url, virtual_time_ms=12000, timeout=45)
    names = re.findall(r'<h4[^>]*>(.*?)</h4>', h, re.S)
    names = [re.sub(r'<[^>]+>', '', n).strip() for n in names]
    names = [n for n in names if len(n) > 3][:8]
    print(url[:55], "->", names)
