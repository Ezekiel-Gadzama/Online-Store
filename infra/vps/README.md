# Online Store — native VPS (no Docker)

Production matches **church-app**: system Postgres, nginx, systemd. Local dev can still use `docker-compose.dev.yml`.

| Host | Role |
|------|------|
| `45.61.177.48` | Production (Cloudzy Utah) |

App root: **`/opt/online-store`**  
Secrets: **`/etc/online-store/server.env`** (Postgres) + **`/opt/online-store/.env`** (app)

Public URLs (IP mode): UI **`:3010`**, API **`:8010`** (Yandex webhooks use `:8010`).

## Deploy code to production (from your PC)

```powershell
cd "C:\Users\ezeki\PycharmProjects\Online Store"
$env:VPS_HOST = "45.61.177.48"
$env:VPS_PASSWORD = "..."   # root
python scripts/deploy_vps.py
```

Uploads the repo, runs `provision.sh` → `database.sh` → `stack.sh`, `init_db`, bootstrap.

## Migrate to a new VPS

```powershell
$env:VPS_OLD_HOST = "45.61.177.48"
$env:VPS_NEW_HOST = "new-ip"
$env:VPS_PASSWORD = "..."
$env:VPS_NEW_PASSWORD = "..."
python scripts/migrate_vps_data.py
```

Uses `scripts/vps_backup.sh` on the source (plain `data.sql` + media + `.env`), then restore on the target.

## On the server

```bash
systemctl status online-store-api
journalctl -u online-store-api -f
nginx -t && systemctl reload nginx
```

Rebuild after manual `git pull` (if you use a Git deploy key later):

```bash
bash /opt/online-store/infra/vps/stack.sh
```

## Optional secrets (not in git)

Copy `infra/vps/external.env.example` to `/etc/online-store/external.env` on the server (Yandex + SMTP). Re-run `stack.sh` to merge into the API environment.