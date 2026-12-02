"""Create the default owner on a fresh native VPS (no users yet). Password from env only."""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app import models
from app.auth import get_password_hash
from app.staff_defaults import DEFAULT_STAFF_PERMISSIONS, DEFAULT_OWNER_RESTRICTIONS


def main() -> None:
    username = (os.environ.get("VPS_DEFAULT_OWNER_USERNAME") or "@kateskate").strip()
    email = (os.environ.get("VPS_DEFAULT_OWNER_EMAIL") or "genx10limited@gmail.com").strip()
    password = (os.environ.get("VPS_DEFAULT_OWNER_PASSWORD") or "").strip()
    business_name = (os.environ.get("VPS_DEFAULT_OWNER_BUSINESS_NAME") or "Kateskate").strip()

    db = SessionLocal()
    try:
        if db.query(models.User).count() > 0:
            print("Users already exist — skip default owner seed")
            return
        if not password:
            print("Set VPS_DEFAULT_OWNER_PASSWORD to seed the default owner on a fresh VPS")
            sys.exit(1)

        if not username.startswith("@"):
            username = f"@{username}"

        owner = models.User(
            email=email,
            hashed_password=get_password_hash(password),
            is_admin=True,
            permissions={},
            owner_restrictions=dict(DEFAULT_OWNER_RESTRICTIONS),
            is_active=True,
            business_name=business_name,
            business_username=username,
        )
        db.add(owner)
        db.commit()
        print(f"Created default owner {username} ({email})")
    finally:
        db.close()


if __name__ == "__main__":
    main()