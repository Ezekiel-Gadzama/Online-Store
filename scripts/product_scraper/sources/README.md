# Site plugins (`sources/`)

| File | Role |
|------|------|
| **`base.py`** | Generic `CatalogSource` contract (all websites) |
| **`registry.py`** | Maps `config/sites.json` → plugin class |
| **`harvest/runner.py`** | Generic download loop (all websites) |
| **`eneba.py`** | **Only Eneba** — Apollo parser + their category URLs |
| **`kinguin.py`** (future) | **Only Kinguin** — their API/HTML pattern |

**Why is there still a file named `eneba`?**  
Because it is the Eneba-specific plugin, not the shared engine. Walmart would not “use `eneba.py` for categories”; you would add `sources/walmart.py` (or read categories from `sites.json` for that `id`) and register it in `registry.py`.

**Categories** for Eneba live in `config/sites.json` under `harvest.category_paths`.

### Roles in `sites.json`

| Role | What it does | Command |
|------|----------------|---------|
| `harvest` | Mass download from one shop (Eneba today) | `run_harvest.py --source eneba` |
| `discover` | New `product.json` from Steam, G2A, Driffle, … | `run_discover.py 500` or `run_collect.py discover 500 steam` |
| `discover_ru` | Yandex Market, Ozon, Wildberries (RU) | `run_discover.py 500 ozon` |
| `crossref` | Price links on products already on disk | `run_handoff.py` with `SKIP_DISCOVER=1` |

Yandex/Ozon/WB do not use `EnebaSource`; they use `discover_ru` → `ru_market_discover.py` (headless search + `save_catalog_item`). International keys stores use `discover` → `store_discover.py`.