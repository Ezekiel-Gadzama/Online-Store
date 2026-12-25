# Web product scraper

Generic pipeline to **download** catalog items into `products/`, **discover** new listings from multiple stores, and **cross-reference** cheapest purchase links. Eneba is the first configured source (`config/sites.json`); physical retail can use `products/Physical product/` later.

## Layout

```
scripts/product_scraper/
  README.md
  paths.py              — products/, Digital product/, Physical product/, state/
  catalog_fields.py     — source_store, source_url, … (+ legacy eneba_* keys)
  catalog_enrich.py     — region_signals, preorder, unique_key
  catalog_identity.py   — harvest_variants axes, dedupe key, title denomination inference
  harvest_region.py     — storefront country from URL path
  yandex_buyer_text.py  — listing_rich_text + yandex_offer.description for all products
  reprofile_regions.py  — batch-enrich entire catalog (--apply writes JSON)
  config/sites.json     — site list (extend for new scrapers)
  price_search.py       — future: search-only, no download

  run_handoff.py        — crossref all on-disk products; optional discover
  run_discover.py       — discover per store
  run_harvest.py        — generic harvest (reads config/sites.json)
  run_eneba_bulk.py     — shim → run_harvest.py --source eneba
  crossref.py           — multi-store price links → product.json
  scraper.py            — Eneba page parse/save (used by sources.eneba)
  sources/              — one CatalogSource class per site
    base.py             — CatalogSource ABC, HarvestContext
    registry.py         — id → class (from sites.json)
    eneba.py            — EnebaSource
  harvest/
    runner.py           — HarvestRunner (same flow for every source)
  store_discover.py     — non-Eneba discover
  adapters/             — per-store HTML helpers

  state/data/           — resume, slugs, FX
  state/logs/

products/
  Digital product/      — current catalog (~all items today)
  Physical product/     — reserved for future physical goods
```

## Commands

```powershell
cd "...\scripts\product_scraper"
pip install websocket-client

# Reusable background Chrome (AdGuard proxy 8118) — same idea as Eneba crossref handoff
python run_chrome_daemon.py start
python run_chrome_daemon.py status

$env:SKIP_DISCOVER = "1"
python -u run_handoff.py

# 11 new shops: harvest 500 each + full crossref (long; run in background)
# Enumeration: Startselect UK uses `https://startselect.com/gb-en/...` (slug/ID paths); harvest `cdkeys` uses CJS (`cjs-cdkeys.com`), not www.cdkeys.com.
# OffGamers: `assets.offgamers.com/offer/categories.json` → `https://www.offgamers.com/gb/{seo_term}`; HRK/Difmark need UK VPN (no alternate domain here).
python -u run_shop_handoff.py --harvest-only 2>&1 | Tee-Object state/logs/shop_handoff.log

python run_harvest.py --new-shops
python run_harvest.py --source eneba

# Startselect / region plan (reprofile → harvest 11 → full crossref → report)
python run_startselect_country_plan.py --phase reprofile --apply
python run_startselect_country_plan.py --phase harvest
$env:CROSSREF_RESUME_FILE = "crossref_resume_full.json"
python run_startselect_country_plan.py --phase crossref-full
python run_country_report.py

# One-off: list/remove junk harvest rows (CSS assets, category URLs). Default is dry-run.
python dev/clean_junk_catalog.py --dry-run
python dev/clean_junk_catalog.py --apply
```

Set `CHROME_USE_DAEMON=0` to fall back to one Chrome process per URL (old behavior).

Progress: `state/data/crossref_resume.json` (Eneba crossref) or `crossref_resume_full.json` (full-catalog run)

```powershell
# Faster full-catalog crossref (API/HTML stores only; skips 11 chrome shop searchers + Kinguin)
$env:CROSSREF_SKIP_CHROME_SHOPS = "1"
$env:CROSSREF_FAST = "1"
$env:CROSSREF_RESUME_FILE = "crossref_resume_full.json"
python run_shop_handoff.py --crossref-only
```

### Region + preorder fields on `product.json`

- `region_signals`, `activation_country`, `is_preorder`, `preorder`, `listing_body`, `review_snippets`
- `harvest_region` / `harvest_site_id` — storefront country from URL (`harvest_region.py`), not only page text
- Harvest dedupe is **`source_url` + `activation_country`**, not URL alone (multi-country same URL is allowed)
- `reprofile_regions.py --apply` enriches ~7k existing files; `--move-folders` when variant path changes
- Crossref uses region-aware queries; sets `purchase_links_region_aware` after refresh

**Migration (existing catalog on `D:\` or repo `products/`):** Run reprofile once so URL-derived `harvest_region` backfills `activation_country` and `unique_key` for Startselect `gb-en`, OffGamers `/gb/`, Recharge `/en/gb/`, etc. No full re-harvest required unless you add new storefront URLs per country later. Optional: `HARVEST_STORE_COUNTRY=United Kingdom` (or `gb`) when harvesting single-URL shops over UK VPN.

After **unique_key / multi-platform** rule changes, re-run `reprofile_regions.py --apply` (dry-run first without `--apply`) so `platforms[]` and keys update; add `--move-folders` only if folder names should follow.

### Catalog identity / variant axes

One checkout URL often covers many purchasable SKUs. The catalog needs **one `product.json` per combination** that changes price or deliverable.

| Axis | In `unique_key` | In folder (`variant_name`) | Typical source today |
| --- | --- | --- | --- |
| Game | yes | yes | Title → `game` |
| Edition | when not Standard (distinct sold edition) | if not Standard | `extract_edition(name)` |
| Platform | only when **single**-platform SKU | yes (`Multi` if several) | `worksOn` + title → `platforms[]`; not split per title keyword |
| Activation region | yes (`region` slot) | yes | URL `harvest_region.py` + `region_signals` → `activation_country` |
| Shared account | yes (`\|shared`) | `_shared` | Title / description |
| Denomination | yes (`harvest_variants`) | suffix when set | Title regex (`catalog_identity.py`); **page dropdown / JSON‑LD still TODO** |
| Season / chapter | yes when inferred | suffix | Title regex |
| Language (activation) | no | no | Eneba `languages[]` stored, **not keyed** |
| Shop SKU / dropdown | yes when in `harvest_variants` | suffix | **Not parsed yet** — pass via `HarvestContext.harvest_variants` or listing metadata |
| Storefront currency | no (metadata) | no | `source_currency` on doc |

**Dedupe while harvesting:** `catalog_identity.listing_dedupe_key(url, activation_country, harvest_variants)` — not URL alone.

**`HarvestContext.harvest_variants`:** optional default axes for a run (e.g. after reading a product-page selector). `generic_shop` also sets `listing_card` for synthetic `#title-…` enumerate URLs and infers denomination from the card title.

**Per-shop harvest (what to extract at save time):**

| Shop | URL vs multi-region | Extract at harvest |
| --- | --- | --- |
| Startselect | Locale path `gb-en/`, `br-en/` | Storefront from URL; platform/edition from title; **country selector on PDP → future HTML** |
| OffGamers | `/gb/`, `/us/` prefix | Country from URL path; denomination from title |
| Recharge.com | `/en/gb/…` | Country from 2nd path segment; product slug = one denomination per URL usually |
| SEAGM | `en-gb/` segments | Locale segment → country; amount often in title |
| Instant Gaming | `/en/{id}-slug` | Platform in slug/title; region from offer text when present |
| MMOGA / CDKeys / HRK / Difmark | Often single URL + VPN | `HARVEST_STORE_COUNTRY`; title for edition/platform |
| Play-Asia / Nuuvem | Mixed | Nuuvem locale path; Play-Asia often title-only region |
| Eneba (legacy) | Usually **one slug per offer** | Apollo `regions[]`, DRM, edition; merchant region in data |
| Gift cards / V-Bucks | Same PDP, many amounts | **Must** set `harvest_variants.denomination` (title inference + dropdown SKU) |

### Filters (marketplace-style)

Shared model: `collect/filters.py`. Full list: **`collect/FILTERS.md`** and `config/marketplace_filter_vocabulary.json`.

Includes: **kind**, **sites**, **query**, **brand(s)**, **price** (USD/RUB), **min/max rating**, **min/max reviews**, **condition**, **in stock**, **free shipping**, **category**, **color**, **size**, **seller**, **prime**, **on sale / discount %**, **sort** (search-time).

Each site declares `supported_filters` in `sites.json`. Strict mode: if you require reviews but the parser did not extract them, the listing is skipped.

Example — physical goods on RU marketplaces:

```powershell
python run_collect.py discover 300 --kind physical --sites ozon,wildberries --brand "Nike" --min-price-rub 3000 --query "кроссовки"
```

International digital with floor price:

```powershell
python run_collect.py discover 100 --kind digital --sites steam,kinguin --brand "Elden" --min-price-usd 10
```

## Migrate legacy flat `products/<Series>/…`

```powershell
python migrate_catalog_layout.py
```

Moves top-level series folders under `Digital product/` and resets crossref resume (path order changes).

## Product media (`media/` folder)

Per-product assets live next to `product.json` under **`media/`** (not `images/`). JSON fields `images` and optional `videos` hold relative paths like `media/cover.jpg`.

```powershell
# One-time: rename legacy images/ → media/ and fix JSON paths
python migrate_images_to_media.py --apply

# Enrich listing photos/videos (Steam API, Eneba gallery, page og:image / trailers)
python enrich_product_media.py --apply --limit 50
python enrich_product_media.py --apply --skip-if-exists --resume

# Web search (Bing / DuckDuckGo / Pinterest via Bing) + quotas: >=8 media, >=1 video
python enrich_product_media.py --apply --web-search --skip-if-sufficient --resume `
  --product-key "wireframewarfare|standard|pc|global"

# Three background workers (partitioned by unique_key hash); logs under state/logs/per_worker_media_enrich/
python dev/media_enrich_supervisor.py
# Detached workers only (supervisor exits — survives IDE background shell end):
python dev/media_enrich_supervisor.py --spawn-only

# Or one worker shard manually (id 0..2):
python dev/media_enrich_workers.py --worker-id 0 --apply

# Dry-run (no writes)
python enrich_product_media.py --limit 3 --web-search

# Env: ONLINE_STORE_PRODUCTS, MEDIA_SKIP_IF_EXISTS=1, MEDIA_ENRICH_MIN_TOTAL=8, MEDIA_ENRICH_MIN_VIDEOS=0 (optional), MEDIA_ENRICH_SLEEP=2.5 (laptop runner uses 1.25), MEDIA_ENRICH_FORCE_WEB_SEARCH=1 to always Bing/DDG when --web-search

# Eneba-linked rows first (missing media quota before satisfied):
python enrich_product_media.py --apply --web-search --skip-if-sufficient --resume --eneba-only --missing-media-first --limit 50
```

**Laptop D:\\ catalog — media + Eneba checkout cost (no payment, no Yandex upload):**

```powershell
# Default: repo products/ (see paths.py). Optional override:
# $env:ONLINE_STORE_PRODUCTS = '<repo>\products'
$env:SUPPLY_BROWSER_HEADED = '1'
$env:SUPPLY_BROWSER_KEEP_OPEN = '1'
$env:PLAYWRIGHT_CHROMIUM_EXECUTABLE = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$env:SUPPLY_STOP_BEFORE_PAY = '1'
$env:SUPPLY_MAX_COST_RATIO = '0'
$env:FULFILLMENT_PAYMENT_METHOD = 'card'
$env:SUPPLY_WALLET_ONLY = '0'
python ..\laptop_eneba_enrich_prices.py --apply --limit 30 --resume
```

**Fast Eneba cart totals only** (single CDP session, parses Sub-total / Service fee / **Total**, `price_basis=eneba_cart_probe`):

```powershell
python ..\eneba_cart_price_batch.py --apply --limit 5 --resume
python ..\eneba_cart_price_batch.py --apply --all --resume
```

Log: `_tmp/eneba_cart_prices.log`. Resume: `state/data/eneba_cart_price_resume.json`.

---

Resume: `state/data/media_enrich_resume.json` (single process) or `media_enrich_resume_w0.json` … per `--worker-id`.