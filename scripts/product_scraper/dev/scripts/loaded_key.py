import re, io, sys, base64
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\loaded_search.html", encoding="utf-8").read()
m = re.search(r'apiKey":"([^"]+)"', h)
enc = m.group(1)
print("apiKey (encoded) len:", len(enc))
dec = base64.b64decode(enc).decode("utf-8", "ignore")
print("apiKey (decoded) len:", len(dec), "|", dec)
# also get applicationId + indexName + priceKey exactly
appid = re.search(r'applicationId":"([A-Z0-9]+)"', h).group(1)
idx = re.search(r'indexName":"([^"]+)"', h).group(1)
print("appId:", appid, "| index:", idx, "| priceKey:", re.search(r'priceKey["\']?\s*[:=]\s*["\']([^"\']+)', h).group(1))
