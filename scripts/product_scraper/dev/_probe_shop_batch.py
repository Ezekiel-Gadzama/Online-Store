import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
pairs = [
    ("mmoga", "https://www.mmoga.com/Steam-Games/"),
    ("seagm", "https://www.seagm.com/en-gb/cd-key"),
    ("offgamers", "https://www.offgamers.com/gb/game-cards"),
    ("hrk", "https://www.hrkgame.com/en/products/trending"),
    ("difmark", "https://difmark.com/en/digital/cd-keys"),
    ("playasia", "https://www.play-asia.com/search/digital/30/1"),
    ("recharge", "https://www.recharge.com/en/gb/gaming"),
    ("nuuvem", "https://www.nuuvem.com/br-en/catalog/all"),
    ("cdkeys", "https://www.cjs-cdkeys.com/categories/All-Products?sort=newest"),
    ("startselect", "https://startselect.com/gb-en/digital-games"),
]
env = os.environ.copy()
env["CHROME_USE_DAEMON"] = "1"
env.setdefault("CHROME_ENUM_VIRTUAL_MS", "70000")
for sid, url in pairs:
    print("==", sid, flush=True)
    r = subprocess.run(
        [sys.executable, "-u", str(ROOT / "dev" / "_probe_one.py"), sid, url],
        env=env,
        cwd=str(ROOT),
    )
    if r.returncode:
        print("FAILED", sid, flush=True)