#!/usr/bin/env python3
"""Upload project to production VPS (native Postgres + systemd + nginx)."""
from __future__ import annotations

import argparse
import os
import secrets
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import quote_plus

import paramiko

PRODUCTION_HOST = "45.61.177.48"
DEFAULT_HOST = PRODUCTION_HOST
DEFAULT_USER = "root"
REMOTE_DIR = "/opt/online-store"

EXCLUDE_DIRS = {
    "node_modules",
    ".git",
    "venv",
    ".venv",
    "__pycache__",
    "yandex market API channel",
    ".cursor",
    "_tmp",
    "dist",
    "build",
    "backups",
    "media",
    "products",
}


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def make_tarball(src: Path) -> Path:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".tar.gz")
    tmp.close()
    out = Path(tmp.name)
    with tarfile.open(out, "w:gz") as tar:
        for path in src.rglob("*"):
            rel = path.relative_to(src)
            parts = set(rel.parts)
            if parts & EXCLUDE_DIRS:
                continue
            if path.is_file():
                if path.name in {".env", "lockfile"} or path.name.endswith(".env"):
                    continue
                if "chrome_bg_profile" in parts or "catalog_split_backup" in parts:
                    continue
                try:
                    tar.add(path, arcname=str(rel).replace("\\", "/"))
                except OSError:
                    continue
    return out


def ssh_run(client: paramiko.SSHClient, cmd: str, timeout: int = 600) -> tuple[int, str, str]:
    print(f"$ {cmd[:200]}...")
    _, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    code = stdout.channel.recv_exit_status()
    out = stdout.read().decode()
    err = stderr.read().decode()
    if out.strip():
        print(out[-4000:])
    if err.strip():
        print(err[-2000:], file=sys.stderr)
    return code, out, err


def build_server_env(host: str) -> str:
    pg_pass = os.environ.get("VPS_POSTGRES_PASSWORD") or secrets.token_urlsafe(24)
    secret = os.environ.get("VPS_SECRET_KEY") or secrets.token_urlsafe(48)
    token = os.environ.get("VPS_YANDEX_TOKEN", "")
    campaign = os.environ.get("VPS_YANDEX_CAMPAIGN_ID", "")
    smtp_pass = os.environ.get("VPS_SMTP_PASSWORD", "")
    smtp_user = os.environ.get("VPS_SMTP_USER", "")
    user = "online_store_user"
    db = "online_store"
    lines = [
        f"POSTGRES_USER={user}",
        f"POSTGRES_PASSWORD={pg_pass}",
        f"POSTGRES_DB={db}",
        f"DATABASE_URL=postgresql://{user}:{quote_plus(pg_pass)}@127.0.0.1:5432/{db}",
        f"SECRET_KEY={secret}",
        f"FRONTEND_URL=http://{host}:3010",
        f"PUBLIC_URL=http://{host}:8010",
        f"YANDEX_MARKET_BUSINESS_ID=217104046",
        f"YANDEX_MARKET_API_TOKEN={token}",
        f"YANDEX_MARKET_CAMPAIGN_ID={campaign}",
        f"SMTP_HOST=smtp.gmail.com",
        f"SMTP_PORT=587",
        f"SMTP_USER={smtp_user}",
        f"SMTP_PASSWORD={smtp_pass}",
        f"VPS_KEEP_EMAIL_SUBSTRING=ezekiel",
    ]
    return "\n".join(lines) + "\n"


def sync_database_url(client: paramiko.SSHClient, remote_dir: str) -> None:
    ssh_run(
        client,
        f"""python3 -c "
from pathlib import Path
from urllib.parse import quote_plus
p = Path('{remote_dir}/.env')
if not p.exists():
    raise SystemExit(0)
text = p.read_text(encoding='utf-8-sig').replace('\\ufeff', '')
lines = {{}}
order = []
for line in text.splitlines():
    s = line.strip()
    if not s or s.startswith('#') or '=' not in s:
        order.append(line)
        continue
    k, v = s.split('=', 1)
    lines[k] = v
    order.append(k)
u = lines.get('POSTGRES_USER') or 'online_store_user'
pw = lines.get('POSTGRES_PASSWORD') or ''
db = lines.get('POSTGRES_DB') or 'online_store'
lines['DATABASE_URL'] = f'postgresql://{{u}}:{{quote_plus(pw)}}@127.0.0.1:5432/{{db}}'
out = []
seen = set()
for item in order:
    if item in lines and item not in seen:
        out.append(f'{{item}}={{lines[item]}}')
        seen.add(item)
for k, v in lines.items():
    if k not in seen:
        out.append(f'{{k}}={{v}}')
p.write_text(chr(10).join(out) + chr(10), encoding='utf-8')
" """,
    )


def deploy_bundle(
    host: str,
    password: str,
    user: str = DEFAULT_USER,
    remote_dir: str = REMOTE_DIR,
    skip_env: bool = False,
    prepare_only: bool = False,
    fresh_install: bool = False,
    code_only: bool = False,
) -> None:
    root = project_root()
    tarball = make_tarball(root)
    print(f"Created archive {tarball} ({tarball.stat().st_size // 1024} KiB)")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, username=user, password=password, timeout=30)

    try:
        ssh_run(client, f"mkdir -p {remote_dir}")
        sftp = client.open_sftp()
        remote_tar = f"{remote_dir}/project.tar.gz"
        sftp.put(str(tarball), remote_tar)
        sftp.close()
        os.unlink(tarball)

        ssh_run(client, f"cd {remote_dir} && tar xzf project.tar.gz && rm -f project.tar.gz")
        ssh_run(
            client,
            f"find {remote_dir}/infra/vps {remote_dir}/scripts -maxdepth 1 -name '*.sh' "
            f"-exec sed -i 's/\\r$//' {{}} \\; 2>/dev/null; "
            f"chmod +x {remote_dir}/infra/vps/*.sh {remote_dir}/scripts/vps_backup.sh 2>/dev/null || true; "
            f"chmod +x {remote_dir}/infra/vps/grant-db.sh 2>/dev/null || true",
        )

        if not skip_env:
            env_body = build_server_env(host)
            sftp = client.open_sftp()
            with sftp.file(f"{remote_dir}/.env", "w") as remote_env:
                remote_env.write(env_body)
            sftp.close()
            print("Wrote remote .env")

        sync_database_url(client, remote_dir)

        if code_only:
            venv = f"{remote_dir}/backend/venv"
            ssh_run(
                client,
                f"sudo -u onlinestore bash -lc "
                f"'{venv}/bin/pip install -q -r {remote_dir}/backend/requirements.txt' "
                f"&& systemctl restart online-store-api",
                timeout=600,
            )
            print(f"\nCode-only deploy done. API: http://{host}:8010/api/health")
            return

        ssh_run(client, f"bash {remote_dir}/infra/vps/provision.sh", timeout=1200)
        if prepare_only:
            print("prepare_only — skipping database/stack (migration will restore)")
            return

        ssh_run(client, f"bash {remote_dir}/infra/vps/database.sh", timeout=600)
        ssh_run(client, f"VPS_IP={host} bash {remote_dir}/infra/vps/stack.sh", timeout=3600)

        ssh_run(
            client,
            f"cd {remote_dir}/backend && sudo -u onlinestore bash -lc "
            f"'source venv/bin/activate && set -a && source {remote_dir}/.env && set +a && "
            f"python init_db.py'",
            timeout=300,
        )
        seed_pw = os.environ.get("VPS_DEFAULT_OWNER_PASSWORD", "")
        if fresh_install and seed_pw:
            seed_path = f"{remote_dir}/backups/.seed-owner.env"
            sftp = client.open_sftp()
            with sftp.file(seed_path, "w") as remote:
                remote.write(f"VPS_DEFAULT_OWNER_PASSWORD={seed_pw}\n")
            sftp.chmod(seed_path, 0o600)
            sftp.close()
            ssh_run(
                client,
                f"cd {remote_dir}/backend && sudo -u onlinestore bash -lc "
                f"'source venv/bin/activate && set -a && source {remote_dir}/.env && set +a && "
                f"set -a && source {seed_path} && set +a && python scripts/seed_default_owner.py "
                f"&& rm -f {seed_path}'",
                timeout=120,
            )
        ssh_run(
            client,
            f"cd {remote_dir}/backend && sudo -u onlinestore bash -lc "
            f"'source venv/bin/activate && set -a && source {remote_dir}/.env && set +a && "
            f"python scripts/vps_bootstrap.py'",
            timeout=120,
        )
        print(f"\nFrontend: http://{host}:3010")
        print(f"Backend:  http://{host}:8010/api/health")
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=os.environ.get("VPS_HOST", DEFAULT_HOST))
    parser.add_argument("--user", default=os.environ.get("VPS_USER", DEFAULT_USER))
    parser.add_argument("--password", default=os.environ.get("VPS_PASSWORD", ""))
    parser.add_argument("--remote-dir", default=REMOTE_DIR)
    parser.add_argument("--skip-env", action="store_true", help="Do not overwrite remote .env")
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Empty database (first production install only). Default for other hosts: full clone from production.",
    )
    parser.add_argument(
        "--code-only",
        action="store_true",
        help="Upload project, pip install, restart API (skip provision/DB/init_db).",
    )
    parser.add_argument(
        "--clone-from",
        default=os.environ.get("VPS_CLONE_FROM", ""),
        help=f"Source host for full data clone (default {PRODUCTION_HOST} when target is not production)",
    )
    args = parser.parse_args()

    if not args.password:
        print("Set VPS_PASSWORD env or pass --password")
        sys.exit(1)

    target = args.host
    if not args.fresh and target != PRODUCTION_HOST:
        clone_from = args.clone_from or PRODUCTION_HOST
        old_password = os.environ.get("VPS_OLD_PASSWORD") or os.environ.get("VPS_PASSWORD_OLD", "")
        if target == clone_from:
            print("Target equals clone source; use --fresh or deploy to a different host.")
            sys.exit(1)
        if not old_password:
            print(
                f"Deploy to {target} requires a full data clone from {clone_from}.\n"
                "Set VPS_OLD_PASSWORD (root on source) or pass --fresh for an empty store."
            )
            sys.exit(1)
        migrate = project_root() / "scripts" / "migrate_vps_data.py"
        import subprocess

        env = {**os.environ, "VPS_OLD_HOST": clone_from, "VPS_NEW_HOST": target, "VPS_NEW_PASSWORD": args.password}
        env["VPS_PASSWORD"] = old_password
        print(f"Full clone: {clone_from} -> {target} (all DB + media + .env)")
        raise SystemExit(subprocess.call([sys.executable, str(migrate)], env=env, cwd=project_root()))

    deploy_bundle(
        host=args.host,
        password=args.password,
        user=args.user,
        remote_dir=args.remote_dir,
        skip_env=args.skip_env,
        fresh_install=args.fresh,
        code_only=args.code_only,
    )


if __name__ == "__main__":
    main()