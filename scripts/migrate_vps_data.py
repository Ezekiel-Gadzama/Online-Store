#!/usr/bin/env python3
"""Backup old VPS (JSON + media + .env), deploy code to new VPS, restore data."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import paramiko

DEFAULT_OLD = "144.172.100.41"
DEFAULT_NEW = "144.172.118.15"
REMOTE_DIR = "/opt/online-store"


def ssh_run(client: paramiko.SSHClient, cmd: str, timeout: int = 600) -> tuple[int, str, str]:
    print(f"$ {cmd[:200]}...")
    _, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    code = stdout.channel.recv_exit_status()
    out = stdout.read().decode()
    err = stderr.read().decode()
    if out.strip():
        print(out[-3000:])
    if err.strip() and code != 0:
        print(err[-1500:], file=sys.stderr)
    return code, out, err


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--old-host", default=os.environ.get("VPS_OLD_HOST", DEFAULT_OLD))
    parser.add_argument("--new-host", default=os.environ.get("VPS_NEW_HOST", DEFAULT_NEW))
    parser.add_argument("--old-password", default=os.environ.get("VPS_PASSWORD", ""))
    parser.add_argument("--new-password", default=os.environ.get("VPS_NEW_PASSWORD", ""))
    parser.add_argument("--backup-only", action="store_true")
    parser.add_argument("--skip-backup", action="store_true", help="Use existing bundle on new host")
    parser.add_argument("--bundle-name", help="export-YYYYMMDD-HHMMSS folder name (without -bundle)")
    args = parser.parse_args()

    if not args.old_password:
        print("Set VPS_PASSWORD for old server")
        return 1
    if not args.backup_only and not args.new_password:
        print("Set VPS_NEW_PASSWORD for new server")
        return 1

    root = Path(__file__).resolve().parents[1]
    local_backups = root / "backups"
    local_backups.mkdir(exist_ok=True)

    tag = args.bundle_name or __import__("datetime").datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    backup_name = tag if tag.startswith("export-") else f"export-{tag}"
    bundle_file = f"{backup_name}-bundle.tar.gz"
    local_tar = local_backups / bundle_file

    if not args.skip_backup:
        old = paramiko.SSHClient()
        old.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        old.connect(args.old_host, username="root", password=args.old_password, timeout=25)
        try:
            ssh_run(
                old,
                f"cd {REMOTE_DIR} && git pull origin main 2>/dev/null || true",
            )
            container_backup_root = "/app/media/.migration-backup"
            code, _, err = ssh_run(
                old,
                f"cd {REMOTE_DIR} && docker compose -f docker-compose.vps.yml exec -T "
                f"-e VPS_HOST={args.old_host} -e BACKUP_ROOT={container_backup_root} backend "
                f"python scripts/db_json_backup.py --tag {backup_name.replace('export-', '')} "
                f"--source-host {args.old_host}",
                timeout=300,
            )
            if code != 0:
                return code

            ssh_run(
                old,
                f"mkdir -p {REMOTE_DIR}/backups && "
                f"rm -rf {REMOTE_DIR}/backups/{backup_name} && "
                f"mv {REMOTE_DIR}/media/.migration-backup/{backup_name} {REMOTE_DIR}/backups/",
                timeout=120,
            )

            code, _, _ = ssh_run(
                old,
                f"cd {REMOTE_DIR} && tar czf backups/{bundle_file} "
                f"backups/{backup_name} media .env",
                timeout=600,
            )
            if code != 0:
                return 1

            sftp = old.open_sftp()
            sftp.get(f"{REMOTE_DIR}/backups/{bundle_file}", str(local_tar))
            sftp.close()
            print(f"Saved local copy: {local_tar} ({local_tar.stat().st_size // 1024} KiB)")
        finally:
            old.close()

    if args.backup_only:
        print("Backup-only complete.")
        return 0

    if not local_tar.is_file() and not args.skip_backup:
        print(f"Missing bundle {local_tar}")
        return 1

    deploy = root / "scripts" / "deploy_vps.py"
    subprocess.run(
        [
            sys.executable,
            str(deploy),
            "--host",
            args.new_host,
            "--password",
            args.new_password,
            "--skip-env",
        ],
        cwd=root,
        check=False,
    )

    new = paramiko.SSHClient()
    new.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    new.connect(args.new_host, username="root", password=args.new_password, timeout=25)
    try:
        if local_tar.is_file():
            sftp = new.open_sftp()
            sftp.put(str(local_tar), f"{REMOTE_DIR}/backups/{bundle_file}")
            sftp.close()

        ssh_run(new, f"mkdir -p {REMOTE_DIR}/backups {REMOTE_DIR}/media")
        ssh_run(new, f"cd {REMOTE_DIR} && tar xzf backups/{bundle_file}")

        ssh_run(
            new,
            f"cd {REMOTE_DIR} && docker compose -f docker-compose.vps.yml down",
            timeout=120,
        )
        ssh_run(new, "docker volume rm online_store_postgres_data 2>/dev/null || true")
        ssh_run(new, "docker volume create online_store_postgres_data")

        patch = f"""python3 <<'PY'
from pathlib import Path
p = Path("{REMOTE_DIR}/.env")
if not p.exists():
    raise SystemExit(1)
t = p.read_text(encoding="utf-8")
t = t.replace("{args.old_host}", "{args.new_host}")
if "PUBLIC_URL=" in t:
    import re
    t = re.sub(r"^PUBLIC_URL=.*$", "PUBLIC_URL=http://{args.new_host}:8010", t, flags=re.M)
else:
    t += "\\nPUBLIC_URL=http://{args.new_host}:8010\\n"
if "FRONTEND_URL=" in t:
    t = re.sub(r"^FRONTEND_URL=.*$", "FRONTEND_URL=http://{args.new_host}:3010", t, flags=re.M)
else:
    t += "\\nFRONTEND_URL=http://{args.new_host}:3010\\n"
p.write_text(t, encoding="utf-8")
print("Updated .env for new host")
PY"""
        ssh_run(new, patch)

        ssh_run(
            new,
            f"cd {REMOTE_DIR} && docker compose -f docker-compose.vps.yml up -d --build",
            timeout=3600,
        )
        ssh_run(
            new,
            f"cd {REMOTE_DIR} && docker compose -f docker-compose.vps.yml exec -T backend python init_db.py",
            timeout=300,
        )
        ssh_run(
            new,
            f"docker cp {REMOTE_DIR}/backups/{backup_name}/full-migration "
            f"online-store-backend:/tmp/full-migration",
            timeout=120,
        )
        ssh_run(
            new,
            f"cd {REMOTE_DIR} && docker compose -f docker-compose.vps.yml exec -T backend "
            f"python scripts/db_json_restore.py /tmp/full-migration --yes",
            timeout=600,
        )
        ssh_run(
            new,
            f"cd {REMOTE_DIR} && docker compose -f docker-compose.vps.yml restart backend frontend",
        )
        ssh_run(new, f"curl -sf http://127.0.0.1:8010/api/health || true")

        print(f"\nNew site: http://{args.new_host}:3010")
        print(f"API:      http://{args.new_host}:8010/api/health")
        print(f"Local backup: {local_tar}")
        print(f"JSON layout: {local_backups / backup_name} (after extracting bundle locally if needed)")
    finally:
        new.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())