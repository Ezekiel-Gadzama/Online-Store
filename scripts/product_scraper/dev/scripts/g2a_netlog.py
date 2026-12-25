import subprocess, tempfile, os, json, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
url = "https://www.g2a.com/search?query=GTA+V"
udd = tempfile.mkdtemp(prefix="chrome_net_")
netlog = os.path.join(udd, "netlog.json")

cmd = [CHROME, "--headless", "--disable-gpu", "--no-sandbox", "--disable-crashpad",
       "--disable-blink-features=AutomationControlled",
       f"--user-data-dir={udd}", "--virtual-time-budget=25000",
       f"--log-net-log={netlog}", "--net-log-capture-mode=IncludeSensitive",
       "--dump-dom", url]
r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=90)

if not os.path.exists(netlog):
    print("no netlog file")
    sys.exit()
data = open(netlog, encoding="utf-8", errors="ignore").read()
print("netlog len:", len(data))
# find POST requests (graphql / search-api)
for m in re.finditer(r'"type":\s*(\d+)[^}]*?"url":\s*"([^"]+)"', data):
    pass
# find graphql / search / post endpoints
for pat in [r'graphql[a-z0-9./_\-]*', r'search-api[a-z0-9./_\-]*', r'"url":"[^"]*(?:search|gateway|graphql)[^"]*"']:
    hits = list(dict.fromkeys(re.findall(pat, data, re.I)))[:10]
    if hits:
        print(pat, "->", hits)
# find POST bodies (query/variables)
for m in re.finditer(r'"query"\s*:\s*"([^"]{10,200})"', data):
    print("GQL QUERY:", m.group(1)[:200])
    break
