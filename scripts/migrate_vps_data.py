#!/usr/bin/env python3
"""Backup Online Store on old VPS, restore on new VPS (systemd + native Postgres).

Requires: pip install paramiko

Environment (never commit):
  VPS_PASSWORD / VPS_OLD_PASSWORD — root on source host
  VPS_NEW_PASSWORD — root on target host
  VPS_OLD_HOST, VPS_NEW_HOST — override defaults (production: 45.61.177.48)
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import paramiko
except ImportError:
    print("Install paramiko:  python -m pip install paramiko", file=sys.stderr)
    raise

PRODUCTION_HOST = "45.61.177.48"
DEFAULT_OLD = os.environ.get("VPS_OLD_HOST", PRODUCTION_HOST)
DEFAULT_NEW = os.environ.get("VPS_NEW_HOST", PRODUCTION_HOST)
REMOTE_SCRIPT = "/root/vps_backup.sh"
APP_DIR = "/opt/online-store"


def ssh_run(
    client: paramiko.SSHClient, cmd: str, timeout: int = 900
) -> tuple[int, str, str]:
    preview = cmd if len(cmd) < 220 else cmd[:217] + "..."
    print(f"$ {preview}")
    _, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    code = stdout.channel.recv_exit_status()
    out = stdout.read().decode(errors="replace")
    err = stderr.read().decode(errors="replace")
    if out.strip():
        print(out[-4000:])
    if err.strip() and code != 0:
        print(err[-2000:], file=sys.stderr)
    return code, out, err


def connect(host: str, password: str) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, username="root", password=password, timeout=30)
    return client


def upload_backup_script(client: paramiko.SSHClient, local_script: Path) -> None:
    sftp = client.open_sftp()
    with sftp.file(REMOTE_SCRIPT, "w") as remote:
        remote.write(local_script.read_text(encoding="utf-8"))
    sftp.close()
    ssh_run(client, f"sed -i 's/\\r$//' {REMOTE_SCRIPT} && chmod +x {REMOTE_SCRIPT}")


def run_backup_on_old(client: paramiko.SSHClient, tag: str, local_repo: Path) -> tuple[str, str]:
    upload_backup_script(client, local_repo / "scripts" / "vps_backup.sh")
    code, out, _ = ssh_run(client, f"bash {REMOTE_SCRIPT} {tag}", timeout=1800)
    if code != 0:
        raise RuntimeError("vps_backup.sh failed on old host")
    bundle = ""
    export_root = ""
    for line in out.splitlines():
        if line.startswith("BUNDLE="):
            bundle = line.split("=", 1)[1].strip()
        if line.startswith("EXPORT_ROOT="):
            export_root = line.split("=", 1)[1].strip()
    if not bundle:
        bundle = f"/root/online-store-export-{tag}-bundle.tar.gz"
    return bundle, export_root


def sftp_get(client: paramiko.SSHClient, remote: str, local: Path) -> None:
    local.parent.mkdir(parents=True, exist_ok=True)
    sftp = client.open_sftp()
    sftp.get(remote, str(local))
    sftp.close()


def restore_on_new(
    client: paramiko.SSHClient,
    bundle_remote: str,
    old_host: str,
    new_host: str,
    repo_root: Path,
) -> None:
    work = "/root/online-store-restore"
    ssh_run(client, f"rm -rf {work} && mkdir -p {work}")
    ssh_run(client, f"cp {bundle_remote} {work}/bundle.tar.gz && tar -xzf {work}/bundle.tar.gz -C {work}")

    code, out, _ = ssh_run(client, f"ls -d {work}/online-store-export-* 2>/dev/null | head -1")
    export_dir = out.strip() or f"{work}/online-store-export-unknown"
    full = f"{export_dir}/full-migration"

    ssh_run(client, f"bash {APP_DIR}/infra/vps/provision.sh", timeout=1200)
    ssh_run(client, f"bash {APP_DIR}/infra/vps/database.sh", timeout=600)
    ssh_run(client, "systemctl stop online-store-api 2>/dev/null || true")
    ssh_run(
        client,
        "sudo -u postgres psql -q -c "
        "\"SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='online_store' AND pid <> pg_backend_pid();\"",
        timeout=60,
    )
    ssh_run(client, "sudo -u postgres psql -q -c 'DROP DATABASE IF EXISTS online_store;'", timeout=60)
    ssh_run(client, f"bash {APP_DIR}/infra/vps/database.sh", timeout=600)

    data_sql = f"{full}/postgres/data.sql"
    if ssh_run(client, f"test -f {data_sql}")[0] != 0:
        raise RuntimeError(f"Missing {data_sql} in backup bundle")

    ssh_run(
        client,
        f"cp {full}/app.env {APP_DIR}/.env && "
        f"sed -i 's/{re.escape(old_host)}/{new_host}/g' {APP_DIR}/.env",
    )

    tmp_sql = "/tmp/online-store-restore-data.sql"
    scrub_sql = "/tmp/online-store-restore-scrubbed.sql"
    ssh_run(
        client,
        f"install -m 644 -o postgres -g postgres {data_sql} {tmp_sql} && "
        f"sed -e '/^SET transaction_timeout/d' "
        f"-e '/^SET idle_in_transaction_session_timeout/d' "
        f"-e '/^\\\\restrict /d' -e '/^\\\\unrestrict /d' "
        f"-e '/^SET default_table_access_method/d' "
        f"{tmp_sql} > {scrub_sql}",
        timeout=120,
    )
    ssh_run(
        client,
        f"sudo -u postgres psql -q -d online_store -v ON_ERROR_STOP=0 -f {scrub_sql}",
        timeout=1800,
    )
    ssh_run(client, f"bash {APP_DIR}/infra/vps/grant-db.sh", timeout=60)

    users = ssh_run(
        client,
        "sudo -u postgres psql -d online_store -Atq -c \"SELECT count(*) FROM users\" 2>/dev/null || echo 0",
        timeout=30,
    )[1].strip()
    stores = ssh_run(
        client,
        "sudo -u postgres psql -d online_store -Atq -c \"SELECT count(*) FROM market_stores\" 2>/dev/null || echo 0",
        timeout=30,
    )[1].strip()
    products = ssh_run(
        client,
        "sudo -u postgres psql -d online_store -Atq -c \"SELECT count(*) FROM products\" 2>/dev/null || echo 0",
        timeout=30,
    )[1].strip()
    print(f"Restored counts: users={users} stores={stores} products={products}")
    readme = f"{export_dir}/README.json"
    if ssh_run(client, f"test -f {readme}")[0] == 0:
        code, meta_out, _ = ssh_run(client, f"cat {readme}", timeout=30)
        if code == 0:
            print(meta_out.strip())
    if users in ("0", "") or (stores in ("0", "") and products in ("0", "")):
        raise RuntimeError(
            "Database restore incomplete (missing users or business data). "
            "Re-run backup from the source VPS with scripts/vps_backup.sh."
        )

    etc_src = f"{full}/etc-online-store"
    if ssh_run(client, f"test -d {etc_src}")[0] == 0:
        ssh_run(client, "mkdir -p /etc/online-store")
        ssh_run(client, f"cp -a {etc_src}/. /etc/online-store/")

    media = f"{full}/media.tar.gz"
    if ssh_run(client, f"test -f {media}")[0] == 0:
        ssh_run(client, f"tar -xzf {media} -C {APP_DIR}", timeout=1800)
        ssh_run(
            client,
            f"chown -R onlinestore:onlinestore {APP_DIR}/media 2>/dev/null || true",
            timeout=120,
        )
        code, media_stat, _ = ssh_run(
            client,
            f"du -sh {APP_DIR}/media 2>/dev/null || echo 'media missing'",
            timeout=60,
        )
        if code == 0:
            print(f"Restored media: {media_stat.strip()}")
    else:
        print("Warning: backup had no media.tar.gz (product images/uploads may be missing)")

    patch = f"""python3 <<'PY'
from pathlib import Path
import re
p = Path("{APP_DIR}/.env")
t = p.read_text(encoding="utf-8")
t = t.replace("{old_host}", "{new_host}")
for key, val in [
    ("PUBLIC_URL", "http://{new_host}:8010"),
    ("FRONTEND_URL", "http://{new_host}:3010"),
]:
    if re.search(rf"^{{re.escape(key)}}=", t, flags=re.M):
        t = re.sub(rf"^{{re.escape(key)}}=.*$", f"{{key}}={{val}}", t, flags=re.M)
    else:
        t += f"\\n{{key}}={{val}}\\n"
p.write_text(t, encoding="utf-8")
PY"""
    ssh_run(client, patch)

    ssh_run(client, f"bash {APP_DIR}/infra/vps/database.sh", timeout=300)
    ssh_run(client, f"VPS_IP={new_host} bash {APP_DIR}/infra/vps/stack.sh", timeout=3600)
    ssh_run(
        client,
        f"cd {APP_DIR}/backend && sudo -u onlinestore bash -lc "
        f"'source venv/bin/activate && set -a && source {APP_DIR}/.env && set +a && "
        f"python scripts/vps_bootstrap.py'",
        timeout=300,
    )
    ssh_run(client, "curl -sf http://127.0.0.1:8010/api/health || curl -sf http://127.0.0.1:8000/api/health || true")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--old-host", default=os.environ.get("VPS_OLD_HOST", DEFAULT_OLD))
    parser.add_argument("--new-host", default=os.environ.get("VPS_NEW_HOST", DEFAULT_NEW))
    parser.add_argument(
        "--old-password",
        default=os.environ.get("VPS_PASSWORD") or os.environ.get("VPS_OLD_PASSWORD", ""),
    )
    parser.add_argument("--new-password", default=os.environ.get("VPS_NEW_PASSWORD", ""))
    parser.add_argument("--backup-only", action="store_true")
    parser.add_argument("--skip-backup", action="store_true")
    parser.add_argument("--bundle-local", type=Path, help="Use existing local bundle tar.gz")
    args = parser.parse_args()

    if not args.skip_backup and not args.old_password:
        print("Set VPS_PASSWORD for old server")
        return 1
    if not args.backup_only and not args.new_password:
        print("Set VPS_NEW_PASSWORD for new server")
        return 1

    root = Path(__file__).resolve().parents[1]
    local_backups = root / "backups"
    local_backups.mkdir(exist_ok=True)

    tag = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    bundle_name = f"online-store-export-{tag}-bundle.tar.gz"
    local_tar = local_backups / bundle_name

    if not args.skip_backup:
        old = connect(args.old_host, args.old_password)
        try:
            bundle_remote, _ = run_backup_on_old(old, tag, root)
            sftp_get(old, bundle_remote, local_tar)
            print(f"Saved {local_tar} ({local_tar.stat().st_size // 1024} KiB)")
        finally:
            old.close()

    if args.backup_only:
        return 0

    if not local_tar.is_file() and args.bundle_local:
        local_tar = args.bundle_local

    if not local_tar.is_file():
        print(f"Missing bundle {local_tar}")
        return 1

    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "deploy_vps", root / "scripts" / "deploy_vps.py"
    )
    deploy_vps = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(deploy_vps)

    deploy_vps.deploy_bundle(
        host=args.new_host,
        password=args.new_password,
        skip_env=True,
        prepare_only=True,
    )

    new = connect(args.new_host, args.new_password)
    try:
        remote_bundle = f"{APP_DIR}/backups/{bundle_name}"
        ssh_run(new, f"mkdir -p {APP_DIR}/backups")
        sftp = new.open_sftp()
        sftp.put(str(local_tar), remote_bundle)
        sftp.close()
        restore_on_new(new, remote_bundle, args.old_host, args.new_host, root)
        print(f"\nUI:  http://{args.new_host}:3010")
        print(f"API: http://{args.new_host}:8010/api/health")
        print(f"Backup: {local_tar}")
    finally:
        new.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())