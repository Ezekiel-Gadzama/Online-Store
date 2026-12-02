#!/usr/bin/env bash
# Native Postgres for Online Store. Run as root after provision.sh.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/online-store}"
ETC=/etc/online-store
DB_NAME=online_store
DB_USER=online_store_user

log() { printf '\033[1m==>\033[0m %s\n' "$*"; }
ok()  { printf '\033[32m  ok\033[0m %s\n' "$*"; }
skip(){ printf '\033[2m  --\033[0m %s\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { echo "run as root" >&2; exit 1; }
[ -f "$ETC/server.env" ] || { echo "run provision.sh first" >&2; exit 1; }
set -a; . "$ETC/server.env"; set +a
export DEBIAN_FRONTEND=noninteractive

log "postgres"
if ! dpkg -s postgresql >/dev/null 2>&1; then
  apt-get install -y -qq postgresql postgresql-contrib >/dev/null
  systemctl enable --now postgresql >/dev/null
  ok "postgresql installed"
else
  skip "postgresql installed"
fi

PG_MAJOR="$(ls /etc/postgresql 2>/dev/null | head -1)"
PGCONF="/etc/postgresql/${PG_MAJOR}/main/postgresql.conf"
if [ -f "$PGCONF" ]; then
  sed -i "s|^#\?listen_addresses.*|listen_addresses = 'localhost'|" "$PGCONF"
  systemctl restart postgresql
  ok "localhost only"
fi

log "role and database"
role_exists=$(sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='${DB_USER}'")
if [ "$role_exists" != "1" ]; then
  sudo -u postgres psql -q -c "CREATE ROLE ${DB_USER} LOGIN PASSWORD \$rot\$${POSTGRES_PASSWORD}\$rot\$"
  ok "role ${DB_USER}"
else
  sudo -u postgres psql -q -c "ALTER ROLE ${DB_USER} PASSWORD \$rot\$${POSTGRES_PASSWORD}\$rot\$"
  skip "role ${DB_USER} (password synced)"
fi

db_exists=$(sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'")
if [ "$db_exists" != "1" ]; then
  sudo -u postgres psql -q -c "CREATE DATABASE ${DB_NAME} OWNER ${DB_USER}"
  ok "database ${DB_NAME}"
else
  skip "database ${DB_NAME}"
fi

# Keep /opt/online-store/.env in sync when present (deploy owns app secrets)
if [ -f "$APP_DIR/.env" ]; then
  python3 <<'PY'
from pathlib import Path
import re
from urllib.parse import quote_plus

app = Path("/opt/online-store/.env")
etc = Path("/etc/online-store/server.env")
secrets = {}
for line in etc.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    secrets[k] = v

text = app.read_text(encoding="utf-8")
user = "online_store_user"
pw = secrets.get("POSTGRES_PASSWORD", "")
db = "online_store"
for key, val in [
    ("POSTGRES_USER", user),
    ("POSTGRES_PASSWORD", pw),
    ("POSTGRES_DB", db),
    ("DATABASE_URL", f"postgresql://{user}:{quote_plus(pw)}@127.0.0.1:5432/{db}"),
]:
    if re.search(rf"^{re.escape(key)}=", text, flags=re.M):
        text = re.sub(rf"^{re.escape(key)}=.*$", f"{key}={val}", text, flags=re.M)
    else:
        text += f"\n{key}={val}\n"
app.write_text(text, encoding="utf-8")
print("synced .env DATABASE_URL -> 127.0.0.1")
PY
fi

if [ -f "${APP_DIR}/infra/vps/grant-db.sh" ]; then
  bash "${APP_DIR}/infra/vps/grant-db.sh"
fi

ok "database ready"