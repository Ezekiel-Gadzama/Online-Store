import subprocess, tempfile, os, json, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
udd = tempfile.mkdtemp(prefix="chrome_net2_")
netlog = os.path.join(udd, "netlog.json")
cmd = [CHROME, "--headless", "--disable-gpu", "--no-sandbox", "--disable-crashpad",
       "--disable-blink-features=AutomationControlled",
       f"--user-data-dir={udd}", "--virtual-time-budget=60000",
       f"--log-net-log={netlog}", "--net-log-capture-mode=IncludeSensitive",
       "--dump-dom", "https://www.g2a.com/search?query=GTA+V"]
r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=120)
print("dom len:", len(r.stdout))
if os.path.exists(netlog):
    data = open(netlog, encoding="utf-8", errors="ignore").read()
    # find any g2a POST or graphql/api request
    urls = set(re.findall(r'"url":\s*"(https?://[^"]+)"', data))
    g2a = [u for u in urls if 'g2a' in u and ('graphql' in u or 'api' in u or 'search' in u or 'gateway' in u)]
    print("g2a api urls:", sorted(g2a)[:15])
    # find POST bodies
    for m in re.finditer(r'"query"\s*:\s*"([^"]{20,300})"', data):
        print("GQL QUERY:", m.group(1)[:250]); break
else:
    print("no netlog")
