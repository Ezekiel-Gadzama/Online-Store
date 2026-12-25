import io, sys, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper")
import scraper

SLUGS = [
    "xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-united-states",
    "xbox-grand-theft-auto-vi-xbox-series-x-s-xbox-live-key-global",
    "psn-grand-theft-auto-vi-ps5-psn-key-united-states",
    "xbox-grand-theft-auto-vi-ultimate-edition-xbox-series-x-s-xbox-live-key-united-states",
    "xbox-grand-theft-auto-vi-ultimate-edition-xbox-series-x-s-xbox-live-key-global",
]

seen = {}
ok = fail = 0
for slug in SLUGS:
    try:
        doc = scraper.process_slug(slug, seen, force=True)
        if doc:
            ok += 1
        else:
            fail += 1
            print(f"[skip/dup] {slug}")
    except Exception as e:
        fail += 1
        print(f"[FAIL] {slug}: {repr(e)[:160]}")
    time.sleep(8)

print(f"\nDONE ok={ok} fail={fail} unique={len(seen)}")
