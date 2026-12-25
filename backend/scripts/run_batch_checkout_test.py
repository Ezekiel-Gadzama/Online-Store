"""Dry-run checkout for a batch of stores (SUPPLY_STOP_BEFORE_PAY + fake card secrets)."""
from __future__ import annotations

from app.supply.buyers.registry import buyer_for
from app.supply.buyers.playwright_flow import run_checkout

TESTS = [
    ("recharge", "https://www.recharge.com/en/gb/paysafecard-players-pass-steam"),
    ("startselect", "https://startselect.com/gb-en/rayman-legends-retold-deluxe-edition-xbox-series-x-s/74719"),
    ("playasia", "https://www.play-asia.com/en/mystereet-yasogami-kaoru-no-chousen/13/70ko29"),
    ("hrk", "https://www.hrkgame.com/en/random-steam-key"),
    ("difmark", "https://difmark.com/en/digital/steam-key/"),
    ("nuuvem", "https://www.nuuvem.com/item/stardew-valley"),
    ("driffle", "https://www.driffle.com/product/yuppie-psycho-europe-xbox-one-xbox-series-xs-xbox-live-digital-key-p10001159"),
    ("loaded", "https://www.loaded.com/zero-gunner-2-pc-steam"),
    ("k4g", "https://www.k4g.com/product/zero-gunner-2-steam-global-cd-key-63B40B7B"),
    (
        "electronicfirst",
        "https://www.electronicfirst.com/indies-lies-pc-steam-preloaded-account",
    ),
    (
        "gameflip",
        "https://gameflip.com/item/indiana-jones-and-the-great-circle-steam-key-global-/36bbd4b8-aa20-4359-b8f1-594e039e3ba7",
    ),
]

if __name__ == "__main__":
    for sid, url in TESTS:
        r = run_checkout(buyer_for(sid), url, 1)
        print(f"{sid}\t{r.status}\t{r.detail[:100]}")