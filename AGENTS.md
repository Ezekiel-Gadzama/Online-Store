# AGENTS.md — Online Store

Entry point for AI tools working in this repository.

## Layout

| Area | Purpose |
| --- | --- |
| `backend/` | FastAPI app (`app.main`), Alembic/init via `init_db.py` |
| `frontend/` | Vite SPA → `frontend/dist` for production |
| `scripts/` | VPS deploy (`deploy_vps.py`, `migrate_vps_data.py`) |
| `docs/` | Human docs; Yandex offline API copies in `docs/yandex-api-reference/` |
| `media/` | Uploaded files (gitignored) |
| `backups/` | Migration bundles (gitignored) |

Production on the VPS: **native** only (`infra/vps/`, `DEPLOY_VPS.md`, `docs/VPS_AGENT_PLAYBOOK.md`).

| VPS | Role |
|-----|------|
| `45.61.177.48` | Production (Cloudzy Utah) |

**Fresh VPS:** native deploy + optional default owner (`VPS_DEFAULT_OWNER_USERNAME=@kateskate`, `VPS_DEFAULT_OWNER_PASSWORD` in shell).  
**New IP (not prod):** full clone from production unless `--fresh`.  
**VPS production:** native `infra/vps/` only (no Docker on server).  
Local laptop: `docker-compose.dev.yml` is fine.

## Agent search (required)

See `.cursor/rules/online-store-agent.mdc`. Summary:

- Do **not** glob the repo root (`**/*`).
- Search `backend/`, `frontend/src/`, `scripts/` first; use tight Grep with `head_limit`.
- Skip `backups/`, `media/`, and `docs/yandex-api-reference/` unless the task is Yandex Partner API integration — then open **one** matching `.txt` file.
- `.cursorignore` and `.cursorindexingignore` list excluded paths.

## Yandex API reference

Regenerate: `python download_yandex_docs.py` → `docs/yandex-api-reference/`.  
Never store those downloads under `.cursor/rules/`.

Task-specific rules (not always on): `.cursor/rules/review-setup-prices.mdc`, `store-template-catalog.mdc`, `yandex-product-cards.mdc`.

## Yandex product cards (key rules)

See `.cursor/rules/yandex-product-cards.mdc` for details. Summary:

- Article numbers (`offerId`/`shopSku`): `MRKT-XXXXXXXX` (e.g. `MRKT-O48KRP02`); never reuse a set SKU.
- Use the correct leaf category: video games `70301474`, software `70167260`, gift certificates `989939`,
  app-store cards `76748492`, online subscriptions `76750224`, console cards `76746760`, game currency `76745028`.
  CapCut Pro is software, not a video game.
- «Издатель» (video games) = offer `vendor` + param `45130831` «Издатель в России»;
  `45130897` is «Разработчик», `45130731` is «Игровая серия» (not brand).
- Pictures are URLs only (no binary upload) and must be **≥200×200 px**; verify dimensions before pushing.
- Selling price = source-store price converted to RUB + **50%** markup (`selling_price_rub`).
- Shared constants/helpers: `backend/app/services/yandex_catalog_rules.py`.

## Supply automation (buy-from-supplier → deliver to Yandex)

Stack lives in `backend/app/supply/`: `orchestrator.py` (`step_job`, `enqueue_for_order`, `pick_pending_job_ids`),
`buyers/playwright_flow.py` (browser checkout), `buyers/shops.py` (per-store configs), `buyers/base.py`,
`purchasable_amount.py` (denomination), `email_ingest.py` (key mail), `worker.py` (poll loop),
`delivery.py` (Yandex `deliverDigitalGoods`), `templates_lib.py` (activation template fill), `alerts.py`.

- **Run shape (local/prod):** backend `uvicorn app.main:app` (serves admin + `periodic_sync`: orders every 60s, products every 15min) **plus** `python -m app.supply.worker` (steps pending jobs every ~20s). The worker needs the checkout browser env (below). Do not run the ad-hoc `_tmp/autonomous_supply.py` instead of these two — that was a one-off shortcut.
- **Checkout browser:** headed Chrome via CDP `:9333`, profile `%LOCALAPPDATA%\OnlineStoreChromeProfile`. **Never close it** — re-login is painful. Reuse via env: `SUPPLY_BROWSER_HEADED=1`, `SUPPLY_BROWSER_KEEP_OPEN=1`, `PLAYWRIGHT_CHROMIUM_EXECUTABLE=C:\Program Files\Google\Chrome\Application\chrome.exe`.
- **Payment:** force the card with `FULFILLMENT_PAYMENT_METHOD=card` + `SUPPLY_WALLET_ONLY=0` (default `.env` is `opay`). `SUPPLY_MAX_COST_RATIO=0` disables the price guard while testing (real value ~0.25 = "skip if checkout cost ≥ 25% of order selling price").
- **Store list (authoritative):** eneba, mmoga, kinguin, driffle, loaded, k4g, electronicfirst, gameflip, cdkeys, recharge, instant_gaming, offgamers. Cloudflare-blocked/dropped: difmark, startselect, g2a, gamivo, playasia, hrk, nuuvem, seagm.
- **Key mail:** `FULFILLMENT_GMAIL_*` (primary) and `FULFILLMENT_FALLBACK_GMAIL_*` (fallback); set both in `.env` on the worker machine. Eneba checkout uses the same primary address for delivery email. Datetimes: always `datetime.now(timezone.utc)` (never naive `utcnow()` into a timestamptz column).
- **Eneba:** deliver the emailed redeem LINK as the code (`link_mode`), **never** drive the browser to open it (`_eneba_collect_key` is a deliberate no-op). CoD products use a "link → callofduty.com/redeem" activation template.
- **Cart/quantity:** clear the site cart before buying, then confirm checkout quantity == order quantity (leftover items caused real bugs).
- **Cloudflare bot wall:** when the page shows "verifying you are human", stop polling and `sleep ~20s` so a human can solve it, then re-check. Constant CDP polling makes Cloudflare keep rejecting.
- **React-Aria radios/comboboxes:** use Playwright native `.click()`/`press_sequentially`, not JS `el.click()` (does nothing on React Aria). JSONB nested-dict edits need `copy.deepcopy` + `flag_modified`.

## Yandex digital offers (critical for delivery)

- An offer is digital only if `downloadable: true` + `model: "DBS"` + email-delivery characteristic `parameterId 74564481 = valueId 74564487` ("почта"), plus the right leaf `marketCategoryId`. Missing `downloadable` → orders come in as **courier** (`delivery.type=DELIVERY`, `digitalItem=false`) and `deliverDigitalGoods` rejects with `digitalReceiveType=null`.
- `create_product()` sets the digital flags; the in-place fixer path (`scripts/fix_supply_yandex_listings.py::_push_row_yandex`) must also call `set_offer_downloadable()` (added) so switches don't regress to physical.
- Orders list sorts by the **actual Yandex order date** `order_created_at` (coalesce with `created_at`), newest first — never by DB `created_at`.

## Activation templates

- Stored in DB table `email_templates`; a digital product points at it via `product.email_template_id`. Body placeholders: `{key}`/`{keys}`/`{code}` and `{extra}` (filled by `templates_lib.fill_activation_template`).
- For the delivery to succeed, the product **must** have an `email_template_id` and the template body must be non-empty ("product has no activation template" otherwise). Keep templates file-tracked (see `scripts/product_scraper/config/`) so a fresh server can re-seed them.

## Product catalog / scraper

- Product catalog lives under `scripts/product_scraper/` — one `product.json` per product. A digital product.json needs `yandex_offer` (shopSku, name, description, vendor, pictures, price, vat, type=DIGITAL), `images` (8) + `videos` (≥1), region/platform/edition axes, and `yandex_selling_price_rub` (source RUB + 50%).
- Media from Pinterest: 8 images (≥200×200) + at least 1 video per product.

## VPS and migration

- **Deploy from laptop:** `DEPLOY_VPS.md`, `scripts/deploy_vps.py`
- **Old → new host:** `docs/BACKUP_AND_MIGRATION.md`, `scripts/migrate_vps_data.py`
- Secrets stay in `.env` on the server — do not commit or paste into chat.

## Local dev

`docker-compose.dev.yml` / `docker-compose.yml` on the laptop is fine; VPS path is separate.

## Cursor agent rules (in repo)

| File | Purpose |
|------|---------|
| `.cursor/rules/cursor-claude-review.mdc` | After Cursor implements, AskQuestion → optional Claude review |
| `.cursor/rules/cross-ai-task-chats.mdc` | SWITCH packets; sibling repos church-app + ai-native-pilot only |
| `.cursor/settings.json` | Workspace Cursor plugins (e.g. Cloudflare) |

Global habits also live in `%USERPROFILE%\.cursor\rules\` on each machine (copy on laptop migration; not in this git repo).