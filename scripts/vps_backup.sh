#!/usr/bin/env bash
# Run as root on the Online Store VPS (native Postgres).
#
#   bash /root/vps_backup.sh [export-tag]
#
# Writes /root/online-store-export-<tag>/ and ...-bundle.tar.gz
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/online-store}"
ETC=/etc/online-store
TAG="${1:-$(date -u +%Y%m%d-%H%M%S)}"
ROOT="/root/online-store-export-${TAG}"
FULL="${ROOT}/full-migration"
GENERIC="${ROOT}/generic-setup"

log() { printf '\033[1m==>\033[0m %s\n' "$*"; }

[ "$(id -u)" -eq 0 ] || { echo "run as root" >&2; exit 1; }
[ -f "$APP_DIR/.env" ] || { echo "missing $APP_DIR/.env" >&2; exit 1; }

mkdir -p "${FULL}/postgres" "${FULL}/nginx" "${FULL}/systemd" "${FULL}/etc-online-store" \
  "${GENERIC}/nginx" "${GENERIC}/systemd"

set -a
env_tmp="/tmp/online-store-backup-$$.env"
sed 's/^\xef\xbb\xbf//' "$APP_DIR/.env" | tr -d '\r' > "$env_tmp"
# shellcheck disable=SC1091
. "$env_tmp"
rm -f "$env_tmp"
set +a
POSTGRES_USER="${POSTGRES_USER:-online_store_user}"
POSTGRES_DB="${POSTGRES_DB:-online_store}"
SOURCE_HOST="$(curl -fsS4 https://api.ipify.org 2>/dev/null || hostname -I | awk '{print $1}')"

log "postgres dump (native)"
if ! systemctl is-active postgresql >/dev/null 2>&1; then
  echo "postgresql service is not running" >&2
  exit 2
fi
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${POSTGRES_DB}'" 2>/dev/null | grep -q 1; then
  echo "database ${POSTGRES_DB} not found" >&2
  exit 2
fi
sudo -u postgres pg_dump --no-owner --no-acl -d "${POSTGRES_DB}" > "${FULL}/postgres/data.sql"

log "app .env"
cp "$APP_DIR/.env" "${FULL}/app.env"
cp "$APP_DIR/.env" "${GENERIC}/app.env"
sed -i \
  -e 's/^\(POSTGRES_PASSWORD=\).*/\1<redacted>/' \
  -e 's/^\(SECRET_KEY=\).*/\1<redacted>/' \
  -e 's/^\(YANDEX_MARKET_API_TOKEN=\).*/\1<redacted>/' \
  -e 's/^\(SMTP_PASSWORD=\).*/\1<redacted>/' \
  "${GENERIC}/app.env" 2>/dev/null || true

if [ -d "$ETC" ]; then
  cp -a "$ETC/." "${FULL}/etc-online-store/"
fi

for f in /etc/nginx/sites-enabled/online-store.conf /etc/nginx/sites-available/online-store.conf; do
  [ -f "$f" ] || continue
  cp "$f" "${FULL}/nginx/$(basename "$f")"
  cp "$f" "${GENERIC}/nginx/$(basename "$f")"
  sed -i "s/${SOURCE_HOST}/<VPS_IP>/g" "${GENERIC}/nginx/$(basename "$f")" 2>/dev/null || true
done

if [ -f /etc/systemd/system/online-store-api.service ]; then
  cp /etc/systemd/system/online-store-api.service "${FULL}/systemd/"
  cp /etc/systemd/system/online-store-api.service "${GENERIC}/systemd/"
fi

log "media"
tar -C "$APP_DIR" -czf "${FULL}/media.tar.gz" media 2>/dev/null || tar -czf "${FULL}/media.tar.gz" -T /dev/null

count_query() {
  sudo -u postgres psql -d "$POSTGRES_DB" -tAc "$1" 2>/dev/null | tr -d '[:space:]' || echo 0
}
USERS="$(count_query "SELECT count(*) FROM users")"
STORES="$(count_query "SELECT count(*) FROM market_stores")"
PRODUCTS="$(count_query "SELECT count(*) FROM products")"
python3 - <<PY
import json
from pathlib import Path
meta = {
    "tag": "${TAG}",
    "source_host": "${SOURCE_HOST}",
    "postgres_db": "${POSTGRES_DB}",
    "postgres_mode": "native",
    "users": int("${USERS}" or 0),
    "market_stores": int("${STORES}" or 0),
    "products": int("${PRODUCTS}" or 0),
}
Path("${ROOT}/README.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
print(f"counts users={meta['users']} stores={meta['market_stores']} products={meta['products']}")
PY

BUNDLE="/root/online-store-export-${TAG}-bundle.tar.gz"
tar -czf "$BUNDLE" -C /root "$(basename "$ROOT")"

log "done"
echo "BUNDLE=$BUNDLE"
echo "EXPORT_ROOT=$ROOT"