# Supply checkout test listings (laptop)

Canonical config: `scripts/product_scraper/config/supply_checkout_test_listings.json`

## Variable-amount products

One PDP URL can sell many amounts (IKEA gift card, Google Play, Netflix BRL, etc.). Catalog stores this on `product.json`:

- `purchasable_amount` — `kind`, `currency`, `min`/`max`, `presets[]`, `supply_choice` (what the bot buys)
- `yandex_listing_group` — documents amounts that share one Yandex card group (one offer per amount on Market)

Harvest fills `purchasable_amount` from HTML when possible; the upsert script merges your `supply_choice`.

Supply checkout reads `purchasable_amount` on each `supply_offers` row (see `backend/app/supply/purchasable_amount.py`).

## Refresh catalog folders

```powershell
cd "C:\Users\ezeki\PycharmProjects\Online Store\scripts\product_scraper"
python dev\upsert_supply_checkout_tests.py
python dev\upsert_supply_checkout_tests.py --enrich-media
```

## DB + Yandex

`PUBLIC_URL` must be reachable by Yandex for pictures (production API, not localhost).

```powershell
cd "C:\Users\ezeki\PycharmProjects\Online Store\backend"
python scripts\publish_supply_checkout_tests_yandex.py --dry-run --store-id 1
python scripts\publish_supply_checkout_tests_yandex.py --apply --store-id 1 --push-yandex
python scripts\sync_supply_offers_from_catalog.py
```

## Product URLs (20 shops)

| Store | Listing |
|-------|---------|
| difmark | https://difmark.com/en/buy-cheap-apple-arcade-membership-3-months-146736 |
| startselect | https://startselect.com/gb-en/variable-ikea-gift-card/73687 — **5 GBP** |
| instant_gaming | https://www.instant-gaming.com/en/1611-buy-human-fall-flat-pc-mac-game-steam/ |
| offgamers | https://www.offgamers.com/product/netflix-gift-cards?offer_id=G1715142705762CV — **34 BRL** |
| recharge | https://www.recharge.com/en/gb/google-play — **5 GBP** |
| mmoga | https://www.mmoga.com/Steam-Games/SCUM.html |
| playasia | https://www.play-asia.com/en/transpawt-train/13/70khhh |
| g2a | https://www.g2a.com/try-to-get-europa-universalis-v-random-1-key-pc-steam-key-global-i10000512994001 |
| gamivo | https://www.gamivo.com/product/steam-gift-card-1-usd |
| kinguin | https://www.kinguin.net/category/297270/blade-ball-currency-global-tokens |
| driffle | https://www.driffle.com/fi/capcut-pro-1-month-global-capcut-account-p9979270 |
| loaded | https://www.loaded.com/injustice-gods-among-us-ultimate-edition-pc |
| k4g | https://k4g.com/product/discord-nitro-trial-discord-global-3-months-cd-key-cd-key-7A46E80F |
| electronicfirst | https://www.electronicfirst.com/call-of-duty-modern-warfare-ii-1-hour-2xp-burger-king-operator-skin-cd-key |
| gameflip | https://gameflip.com/item/ori-and-the-blind-forest-definitive-edition-windows-pc-key-us-instant/d6846518-0404-4f55-9995-d7bb2800fdff |
| eneba | https://www.eneba.com/us/nintendo-fortnite-wildcat-bundle-nintendo-switch-eshop-key-europe |
| cdkeys | https://www.cjs-cdkeys.com/products/Zombie-Driver-Ultimate-Edition-XBOX-One-%7B47%7D-Xbox-Series-X%7CS-Account.html |
| hrk | https://www.hrkgame.com/en/product/steam-wallet-gift-card-5-gbp-europe |
| nuuvem | https://www.nuuvem.com/item/steam-gift-card-r-50-brazil |
| seagm | https://www.seagm.com/en-gb/google-play-gift-card-usd-5 |