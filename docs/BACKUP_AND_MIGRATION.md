# Backup and server migration

| Host | IP | Notes |
|------|-----|--------|
| Production VPS | `45.61.177.48` | **Native** Postgres + systemd + nginx |

See `infra/vps/README.md` for stack layout.

Prefer **`scripts/vps_backup.sh`** on the server. Each bundle includes:

| Artifact | Contents |
|----------|----------|
| `postgres/data.sql` | Full DB (users, stores, products, settings) |
| `media.tar.gz` | Uploaded files under `/opt/online-store/media/` |
| `app.env` | Application `.env` (secrets redacted in the generic copy) |
| `nginx/`, `systemd/`, `etc-online-store/` | Optional server config snapshot |

`migrate_vps_data.py` restores **database + media + `.env`**, patches host URLs, then runs `stack.sh`.

Fresh **`deploy_vps.py --fresh`** only ships code from your laptop (no `media/` in the tarball — gitignored). Use migrate/clone for real data and files.

## Migrate to a new VPS

```powershell
$env:VPS_OLD_HOST = "45.61.177.48"
$env:VPS_NEW_HOST = "new-ip"
$env:VPS_PASSWORD = "..."        # source root
$env:VPS_NEW_PASSWORD = "..."    # target root
python scripts/migrate_vps_data.py
```

Bundle on the source host: `/root/online-store-export-<tag>-bundle.tar.gz`  
Copy pulled to laptop: `backups/online-store-export-<tag>-bundle.tar.gz`

Restore on the **new** host loads **plain SQL** (`data.sql`), **extracts media**, then `infra/vps/grant-db.sh`.

## Yandex push notifications

After changing server IP, set Partner cabinet URL to:

`http://<new-host>:8010/api/webhooks/yandex-market/notifications`

Update `PUBLIC_URL` and `FRONTEND_URL` in `/opt/online-store/.env` (or Settings → Configure API).