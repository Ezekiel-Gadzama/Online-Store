# Backup and server migration

## Local backup layout

After export, under `backups/export-<timestamp>/`:

| Folder | Use |
|--------|-----|
| `generic-setup/` | Logins, store, templates — **Yandex/SMTP tokens redacted**. New test VPS; set API keys in Settings. |
| `full-migration/` | **All tables** including orders, keys, credentials. Clone production. |
| `README.json` | Row counts and metadata. |

Bundle: `backups/export-<timestamp>-bundle.tar.gz` also includes `media/` and `.env` (from the server).

## Commands

```powershell
# Export on server (writes to host backups/ via mounted media)
docker compose -f docker-compose.vps.yml exec -T `
  -e BACKUP_ROOT=/app/media/.migration-backup backend `
  python scripts/db_json_backup.py --tag YYYYMMDD-HHMMSS

# Old → new VPS (set VPS_PASSWORD and VPS_NEW_PASSWORD in the shell)
python scripts/migrate_vps_data.py
```

For a **full DB clone**, `pg_dump` + `psql` (same `.env` `POSTGRES_USER` / `POSTGRES_DB`) is more reliable than JSON if restore hits type errors.

## Yandex push notifications

After changing server IP, update the URL in Partner cabinet to:

`http://<new-host>:8010/api/webhooks/yandex-market/notifications`

Also set `PUBLIC_URL` and `FRONTEND_URL` in server `.env` (Settings → Configure API shows suggested URLs).