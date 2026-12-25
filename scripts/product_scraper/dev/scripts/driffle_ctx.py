import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
h = open(r"C:\Users\ezeki\PycharmProjects\Online Store\scripts\eneba_scraper\driffle_headless.html", encoding="utf-8").read()
i = h.lower().find("grand theft auto vi")
print(re.sub(r"\s+", " ", h[i-600:i+400]))
