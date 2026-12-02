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

Task-specific rules (not always on): `.cursor/rules/review-setup-prices.mdc`, `store-template-catalog.mdc`.

## VPS and migration

- **Deploy from laptop:** `DEPLOY_VPS.md`, `scripts/deploy_vps.py`
- **Old → new host:** `docs/BACKUP_AND_MIGRATION.md`, `scripts/migrate_vps_data.py`
- Secrets stay in `.env` on the server — do not commit or paste into chat.

## Local dev

`docker-compose.dev.yml` / `docker-compose.yml` on the laptop is fine; VPS path is separate.