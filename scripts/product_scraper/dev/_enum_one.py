import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harvest.shop_enumerate import enumerate_shop, _SITE_PLANS

sid = sys.argv[1]
target = int(sys.argv[2]) if len(sys.argv) > 2 else 30
os.environ.setdefault("CHROME_USE_DAEMON", "1")
seed = (_SITE_PLANS.get(sid, {}).get("chrome_seeds") or [""])[0]
print("seed", seed, flush=True)
ids = enumerate_shop(sid, target, existing={})
print(sid, len(ids), flush=True)
for k in list(ids.keys())[:3]:
    print(" ", k, flush=True)