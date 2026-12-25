"""Create generic activation templates per product kind and tag every product.json.

Adds two tracked templates (direct key vs eneba redeem-link) to
config/activation_templates.json, seeds them into the DB, and writes
``activation_template_key`` into every digital product.json so the template
assignment is portable and reproducible on a fresh server.

Run: python scripts/product_scraper/assign_activation_templates.py [--apply]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent
sys.path.insert(0, str(PKG))
sys.path.insert(0, str(PKG.parent.parent / "backend"))

from paths import iter_product_json_files  # noqa: E402

CONFIG = PKG / "config" / "activation_templates.json"

_TEMPLATES = [
    {
        "key": "digital_link",
        "name": "Digital key via redeem link (Eneba)",
        "body": (
            "Спасибо за покупку!\n\n"
            "Ваш ключ — это ссылка получения товара. Она указана выше в поле «Ключ активации».\n\n"
            "Как получить ключ:\n"
            "1. Откройте ссылку из поля «Ключ активации» в браузере.\n"
            "2. Если появится проверка «Подтвердите, что вы человек», пройдите её.\n"
            "3. Отметьте правильную платформу и регион.\n"
            "4. Нажмите «Display the key» (Показать ключ) и скопируйте полученный код.\n\n"
            "Как активировать ключ:\n"
            "1. Откройте официальный сайт платформы и войдите в свой аккаунт.\n"
            "2. Введите скопированный код и подтвердите.\n\n"
            "Если возникнут вопросы, напишите в чат заказа."
        ),
        "random_key": False,
        "required_login": False,
        "activate_till_days": 30,
    },
    {
        "key": "digital_key",
        "name": "Digital activation key (direct code)",
        "body": (
            "Спасибо за покупку!\n\n"
            "Ваш ключ активации: {key}\n\n"
            "Как активировать:\n"
            "1. Откройте официальный сайт платформы (Steam, Xbox, PlayStation и т.д.).\n"
            "2. Войдите в свой аккаунт.\n"
            "3. Введите ключ активации и подтвердите.\n\n"
            "Если возникнут вопросы, напишите в чат заказа."
        ),
        "random_key": False,
        "required_login": False,
        "activate_till_days": 30,
    },
]


def _template_key(doc: dict) -> str:
    source = " ".join(str(x or "") for x in (doc.get("catalog_source"), doc.get("source_store"), doc.get("notes"))).lower()
    if "eneba" in source:
        return "digital_link"
    return "digital_key"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    # 1. Update tracked JSON with the generic templates (merge by key).
    payload = {"templates": [], "product_template_map": {}}
    if CONFIG.is_file():
        try:
            payload = json.loads(CONFIG.read_text(encoding="utf-8"))
        except Exception:
            payload = {"templates": [], "product_template_map": {}}
    by_key = {t.get("key"): t for t in payload.get("templates") or []}
    for t in _TEMPLATES:
        by_key[t["key"]] = t
    payload["templates"] = list(by_key.values())
    CONFIG.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2. Tag every digital product.json with activation_template_key.
    files = sorted(iter_product_json_files())
    tagged = 0
    for pf in files:
        try:
            doc = json.loads(pf.read_text(encoding="utf-8"))
        except Exception:
            continue
        key = _template_key(doc)
        if doc.get("activation_template_key") == key:
            continue
        doc["activation_template_key"] = key
        tagged += 1
        if args.apply:
            pf.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"assign_templates: catalog_files={len(files)} tagged={tagged} apply={args.apply} templates={len(payload['templates'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
