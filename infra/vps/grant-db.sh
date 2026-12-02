#!/usr/bin/env bash
# After pg_restore/pg_dump restore: app role must read/write all tables.
set -euo pipefail
DB_USER="${DB_USER:-online_store_user}"
DB_NAME="${DB_NAME:-online_store}"
sudo -u postgres psql -q -d "$DB_NAME" <<SQL
GRANT USAGE ON SCHEMA public TO ${DB_USER};
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO ${DB_USER};
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO ${DB_USER};
GRANT ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public TO ${DB_USER};
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO ${DB_USER};
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO ${DB_USER};
SQL