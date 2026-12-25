# Deploy Online Store on VPS (native — no Docker)

| Role | IPv4 | SSH |
|------|------|-----|
| Production (Cloudzy Utah) | `45.61.177.48` | `ssh root@45.61.177.48` |

Install path: **`/opt/online-store`**  
Stack: **system Postgres**, **nginx** (`3010` UI, `8010` API), **systemd** `online-store-api`  
Scripts: `infra/vps/provision.sh`, `database.sh`, `stack.sh`

Production uses **native** stack only. Laptop dev: `docker-compose.dev.yml`.

**Code-only deploy (same production host):** `deploy_vps.py --skip-env --code-only` (keeps DB + media; does **not** upload local `products/` scrape tree).

**New IP later:** `migrate_vps_data.py` (full DB + media + `.env`) or `deploy_vps.py` to another host (auto-clones from production).

## Deploy from your PC

```powershell
cd "C:\Users\ezeki\PycharmProjects\Online Store"
$env:VPS_PASSWORD = "..."   # root on production
$env:VPS_HOST = "45.61.177.48"
python scripts/deploy_vps.py
```

**Rare empty host:** `--fresh` + `VPS_DEFAULT_OWNER_PASSWORD` (seeds `@kateskate`).

**Staging / second IP** — full clone from production unless `--fresh`:

```powershell
$env:VPS_HOST = "other-ip"
$env:VPS_PASSWORD = "..."        # root on target
$env:VPS_OLD_PASSWORD = "..."    # root on 45.61.177.48
python scripts/deploy_vps.py
```

## Migrate production → new VPS

```powershell
$env:VPS_OLD_HOST = "45.61.177.48"
$env:VPS_NEW_HOST = "new-ip"
$env:VPS_PASSWORD = "..."        # root on source
$env:VPS_NEW_PASSWORD = "..."    # root on target
python scripts/migrate_vps_data.py
```

Backs up via `scripts/vps_backup.sh` (plain SQL + media + `.env`). Restore is native only.

## On the server

```bash
systemctl status online-store-api
journalctl -u online-store-api -f
nginx -t && systemctl reload nginx
```

Postgres role password out of sync with `.env`:

```bash
set -a && source /opt/online-store/.env && set +a
sudo -u postgres psql -c "ALTER ROLE \"$POSTGRES_USER\" WITH PASSWORD '$POSTGRES_PASSWORD';"
systemctl restart online-store-api
```

## Yandex

Push notification URL:

`http://45.61.177.48:8010/api/webhooks/yandex-market/notifications`

See `infra/vps/README.md` for optional `/etc/online-store/external.env`.