import io, sys, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import scraper

SLUGS = [
    "xbox-grand-theft-auto-vi-ultimate-edition-xbox-series-x-s-xbox-live-key-united-states",
    "xbox-grand-theft-auto-vi-ultimate-edition-xbox-series-x-s-xbox-live-key-global",
    "nintendo-stardew-valley-nintendo-switch-eshop-key-north-america",
    "other-minecraft-java-bedrock-edition-pc-official-website-key-united-states",
]

seen = scraper.load_existing_keys()
ok = fail = 0
for slug in SLUGS:
    try:
        doc = scraper.process_slug(slug, seen)
        ok += 1 if doc else 0
        fail += 0 if doc else 1
    except Exception as e:
        fail += 1
        print(f"[FAIL] {slug}: {repr(e)[:140]}")
    time.sleep(6)
print(f"\nDONE ok={ok} fail={fail} unique={len(seen)}")
