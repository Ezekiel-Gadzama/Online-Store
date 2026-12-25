import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harvest.shop_enumerate import _SITE_PLANS
from headless import chrome_fetch

for sid, plan in _SITE_PLANS.items():
    seed = (plan.get("chrome_seeds") or [None])[0]
    if not seed:
        print(sid, "no seed")
        continue
    h = chrome_fetch(seed, virtual_time_ms=35000, timeout=120)
    title = re.search(r"<title[^>]*>([^<]+)", h or "", re.I)
    t = (title.group(1) if title else "")[:50]
    ig = len(re.findall(r'href="(/en/\d+-[^"]+)"', h or ""))
    anyp = len(re.findall(r'href="([^"]*(?:product|/en/\d+-|/p/|/game/)[^"]*)"', h or "", re.I))
    cf = "just a moment" in (h or "").lower()[:5000]
    print(f"{sid:16} cf={cf} len={len(h or '')} ig={ig} links={anyp} title={t!r}")