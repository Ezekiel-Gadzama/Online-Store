# VPS agent playbook (generic — copy to any repo)

Use this when you attach an AI agent to **deploy**, **migrate**, or **provision** a VPS.  
Per-project values live in that repo’s `AGENTS.md` and `.cursor/rules/vps-project.mdc`.

---

## Copy-paste prompt for any project agent

```
VPS policy for this repo:

1. DEFAULT layout on the server is NATIVE (system Postgres, nginx, systemd). Do NOT install or use Docker on the VPS unless I explicitly say "use Docker on the VPS" or pass the project's --docker flag.

2. LOCAL dev may still use Docker/docker-compose on my laptop — that is separate from production on the VPS.

3. INITIAL SETUP (new empty VPS):
   - Run the repo's native deploy script (e.g. scripts/deploy_vps.py, infra/vps/).
   - Apply the project's DEFAULT SEED account (owner/admin) documented in AGENTS.md — not a full production clone.
   - Never commit secrets; read passwords only from my shell env or server files I already created.

4. MIGRATION (move from an existing VPS):
   - Always clone FULL data: database, media/uploads, and app .env (and project-specific /etc/* if the repo defines them).
   - Source on Docker → target NATIVE unless I said Docker on the new host.
   - Source NATIVE → target NATIVE unless I said Docker on the new host.
   - Migration must NOT use the default seed account path; it restores real users and tenants from the source.

5. SECOND VPS (staging/dev on another IP):
   - Default: full clone from PRODUCTION_HOST in AGENTS.md (not empty DB).
   - Use --fresh only when I want an empty stack with the default seed account only.

6. After DB restore on native layout, always run grant/ownership steps so the app DB user can read/write (this repo's infra/vps/grant-db.sh or equivalent).

7. Verify before finishing: user/tenant counts and at least one business-critical row count (e.g. stores, churches) match README in the backup bundle; fail if zero when source was non-empty.

Read this repo's AGENTS.md "VPS" table for PRODUCTION_HOST, DEFAULT_SEED, and script names.
```

---

## Per-project table (fill in each repo)

| Field | Online Store | church-app (example) |
|--------|----------------|----------------------|
| Production host | `45.61.177.48` | (your prod IP / domain) |
| Default seed | `@kateskate` owner — env `VPS_DEFAULT_OWNER_*` | sandbox tenant / seed in `database.sh --seed` |
| Native deploy | `scripts/deploy_vps.py` | `infra/vps/instance.sh sandbox` |
| Native migrate | `scripts/migrate_vps_data.py` | `scripts/migrate_vps_data.py` |
| Infra | `infra/vps/{provision,database,stack,grant-db}.sh` | `infra/vps/*.sh` |
| Docker on VPS | **Not used** — native only | **Not used** on server per README |
| Local Docker | `docker-compose.dev.yml` | `docker-compose.yml` (laptop) |

---

## Online Store specifics

- **Seed defaults:** `VPS_DEFAULT_OWNER_USERNAME` (default `@kateskate`), `VPS_DEFAULT_OWNER_EMAIL`, `VPS_DEFAULT_OWNER_PASSWORD` (required on `--fresh` deploy from laptop).
- **Clone source:** `45.61.177.48` when deploying to another IP without `--fresh`.
- **Backup:** `scripts/vps_backup.sh` on production (native Postgres, `data.sql` + `media.tar.gz`).

See `DEPLOY_VPS.md` and `docs/BACKUP_AND_MIGRATION.md`.