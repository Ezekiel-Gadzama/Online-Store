import re, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
txt = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\sample_detail.html", encoding="utf-8").read()

# JSON-LD blocks
for i, m in enumerate(re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', txt, re.S)):
    raw = m.group(1).strip()
    print(f"===== JSON-LD #{i} (len {len(raw)}) =====")
    try:
        j = json.loads(raw)
        print(json.dumps(j, ensure_ascii=False, indent=1)[:2500])
    except Exception as e:
        print("parse err", e, raw[:500])
    print()
