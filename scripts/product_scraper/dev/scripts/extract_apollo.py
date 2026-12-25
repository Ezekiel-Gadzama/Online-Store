import re, json, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
txt = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\sample_detail.html", encoding="utf-8").read()

m = re.search(r'<script id="__APOLLO_STATE__" type="application/json">(.*?)</script>', txt, re.S)
print("found:", bool(m))
if m:
    raw = m.group(1)
    print("raw len", len(raw))
    try:
        j = json.loads(raw)
    except Exception as e:
        print("parse err", e)
        # maybe trailing comma etc; try to save and see
        open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\apollo_state_raw.txt","w",encoding="utf-8").write(raw)
        raise SystemExit
    open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\apollo_state.json","w",encoding="utf-8").write(json.dumps(j, ensure_ascii=False, indent=1))
    print("parsed OK, top keys count:", len(j))
    # print key names
    for k in list(j.keys())[:60]:
        print("KEY:", k[:120])
