import io, sys, re, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
from headless import chrome_fetch

for url in [
    "https://loaded.com/",
    "https://loaded.com/search?q=GTA+V",
]:
    h = chrome_fetch(url, virtual_time_ms=20000, timeout=60)
    title = re.search(r"<title[^>]*>(.*?)</title>", h, re.S)
    t = title.group(1).strip()[:45] if title else ""
    gta = "Grand Theft" in h or "GTA V" in h or "gta-5" in h.lower()
    prices = len(re.findall(r'[\d]+[.,]\d{2}\s*(?:€|\$|£)', h))
    # platform markers
    markers = [m for m in ["shopify", "woocommerce", "meilisearch", "algolia", "__NEXT_DATA__", "nuxt"] if m in h.lower()]
    print(f"[{url}] len={len(h)} | title={t!r} | GTA={gta} | prices={prices} | markers={markers}")
