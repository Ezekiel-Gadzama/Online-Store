import io, sys, time, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import scraper

SEEDS = [
    "xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-united-states",
    "xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-global",
    "nintendo-stardew-valley-nintendo-switch-eshop-key-north-america",
    "other-minecraft-java-bedrock-edition-pc-official-website-key-united-states",
]

seen = {}
for slug in SEEDS:
    try:
        r = scraper.process_slug(slug, seen)
        print(f"[{slug}] -> {r is not None}")
    except Exception as e:
        print(f"[{slug}] FAIL {repr(e)[:160]}")
    time.sleep(6)

print("\nDONE. unique products:", len(seen))
