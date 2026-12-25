# Marketplace filters

Not every site exposes every field. Filters are **strict**: if you set `--min-reviews 100` and the scraper did not read review count from the page, that listing is skipped.

Vocabulary is documented in `config/marketplace_filter_vocabulary.json` (based on common API shapes e.g. [Apinoa marketplace filters](https://apinoa.com/en/docs/api-reference/marketplaces/filters), Amazon-style search params, and [Baymard PLP essentials](https://baymard.com/research-articles/current-state-product-list-and-filtering): price, ratings, color, size, brand).

## Supported dimensions

| Filter | CLI | Notes |
|--------|-----|--------|
| Catalog kind | `--kind` | digital / physical / both |
| Sites | `--sites` | ids from `sites.json` |
| Search | `--query` | Seeds discover search |
| Brand | `--brand` | Substring |
| Brands | `--brands` | Nike,Adidas — exact brand or name match |
| Price USD/RUB | `--min-price-usd` … | Already wired |
| Rating | `--min-rating` / `--max-rating` | 0–5 stars |
| Reviews | `--min-reviews` / `--max-reviews` | Count of ratings |
| Condition | `--condition` | new,used,refurbished,… |
| In stock | `--in-stock-only` | Needs `in_stock` from scraper |
| Free shipping | `--free-shipping-only` | |
| Category | `--category` / `--category-id` | |
| Color / size | `--color` / `--size` | Facets when parsed |
| Seller | `--seller` / `--seller-id` | |
| Prime | `--prime-only` | Amazon-like |
| Deals | `--on-sale-only` / `--min-discount-percent` | |
| Sort | `--sort` | Applied at search time when site code supports it |

Per-site honesty: `sites.json` → `supported_filters` lists what that integration can supply. `DiscoverRunner` can skip sites that cannot honor active filters.

## Examples

```powershell
python run_collect.py discover 200 --sites ozon --min-rating 4.5 --min-reviews 50 --brand "Sony" --min-price-rub 5000

python run_collect.py discover 100 --sites steam --min-rating 4 --min-reviews 500 --max-price-usd 30 --condition new
```

Digital keys rarely have reviews; for game keys use price + brand. Physical marketplace runs benefit from rating/review filters once parsers extract them from Ozon/WB/Yandex HTML.