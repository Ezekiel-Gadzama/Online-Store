"""Russian titles/descriptions: Netflix subscriptions on a personal account (not shared)."""
from __future__ import annotations

import re
from typing import Optional, Tuple

_IDEMPOTENT_SNIPPET = "ваш личный аккаунт Netflix"
_ONE_MONTH = "подписка на 1 месяц"
_PERSONAL_RU = "личный аккаунт"
_PLATFORMS_SHORT = "ПК, смартфон, планшет, ТВ"

DESCRIPTION_INTRO = f"""\
Устройства и платформы: {_PLATFORMS_SHORT} (Smart TV).

Важно: это подписка на 1 месяц на ваш личный аккаунт Netflix. Это не общий доступ, не «шаринг» и не аккаунт, которым пользуются другие покупатели.

Как получить подписку
1. У вас уже есть Netflix — оформляем или продлеваем выбранный тариф на ваши логин и пароль. Доступ только у вас.
2. Аккаунта нет — регистрируем новый личный аккаунт на вашу почту; пароль и профиль принадлежат только вам.

Что написать после оплаты
Напишите в чат заказа на Яндекс Маркете: email от Netflix (и при необходимости пароль) либо укажите, что нужен новый личный аккаунт. Ответим в рабочие часы и доведём подключение до конца.

Netflix — товарный знак Netflix, Inc. Продавец не аффилирован с Netflix."""


def _is_gift_card(name: str, description: Optional[str]) -> bool:
    blob = f"{name} {description or ''}".lower()
    return any(
        x in blob
        for x in (
            "gift card",
            "gift-card",
            "подарочн",
            "код активации",
            "карта пополнения",
            "try gift",
            "voucher",
        )
    )


def in_netflix_subscription_group(name: str, description: Optional[str] = None) -> bool:
    if _is_gift_card(name, description):
        return False
    n = (name or "").lower()
    if "netflix" not in n and "нетфлик" not in n:
        return False
    if any(
        x in n
        for x in (
            "card denomination",
            "standard netflix",
            "premium netflix",
            "стандартный netflix",
            "базовый netflix",
            "1080p",
            "720p",
            "4k",
            "hdr",
            "подписк",
            "subscription",
            "личный аккаунт",
            "personal account",
            "4 devices",
            "4 устройств",
        )
    ):
        return True
    if re.search(r"netflix.*\d+\s*мес", n, re.I):
        return True
    return False


def _tier_from_name(name: str) -> str:
    n = (name or "").lower()
    if re.search(r"premium|4k|hdr|4 устройств|4 devices", n, re.I):
        return "premium"
    if re.search(r"стандартн|standard|1080", n, re.I):
        return "standard"
    if re.search(r"базов|basic|720", n, re.I):
        return "basic"
    m = re.search(r"card denomination:\s*(\d+)", name or "", re.I)
    if m:
        code = m.group(1)
        if code == "15":
            return "premium"
        if code == "12":
            return "standard"
        if code == "7":
            return "basic"
    return "premium"


def build_title(old_name: str) -> str:
    o = (old_name or "").strip()
    if not o:
        return o

    tier = _tier_from_name(o)
    common_tail = f"— {_PERSONAL_RU}, {_ONE_MONTH}, {_PLATFORMS_SHORT}"

    if tier == "premium":
        return (
            f"Netflix Premium 4K + HDR, до 4 устройств {common_tail}"
        )
    if tier == "standard":
        return (
            f"Стандартный Netflix 1080p Full HD, до 2 устройств {common_tail}"
        )
    if tier == "basic":
        return f"Базовый Netflix 720p HD {common_tail}"

    return f"{o} — {_PERSONAL_RU}, {_ONE_MONTH}, {_PLATFORMS_SHORT}"


def build_description(old_name: str, old_description: Optional[str]) -> str:
    title = build_title(old_name)
    tier = _tier_from_name(old_name)
    body = (old_description or "").strip()

    tier_line = ""
    if tier == "premium":
        tier_line = (
            "Тариф: Netflix Premium — Ultra HD 4K, HDR, просмотр на до 4 устройствах "
            f"одновременно ({_PLATFORMS_SHORT}).\n"
        )
    elif tier == "standard":
        tier_line = (
            "Тариф: Netflix Standard — Full HD 1080p, просмотр на до 2 устройствах "
            f"одновременно ({_PLATFORMS_SHORT}).\n"
        )
    elif tier == "basic":
        tier_line = (
            f"Тариф: Netflix Basic — HD 720p ({_PLATFORMS_SHORT}).\n"
        )

    block = tier_line + DESCRIPTION_INTRO

    if (
        _IDEMPOTENT_SNIPPET in body
        and "планшет" in body
        and "тв" in body.lower()
        and "не шаринг" not in (build_title(old_name))
        and title == build_title(old_name)
    ):
        # Still refresh if title missing platforms
        if _PLATFORMS_SHORT.split(",")[2].strip() in title:
            return body if body.startswith(title) else f"{title}\n\n{block}"

    if re.fullmatch(r"Card denomination:\s*\d+", body, re.I):
        body = ""

    parts = [title, "", block]
    extra = body
    if extra and extra != title and _IDEMPOTENT_SNIPPET not in extra:
        parts.extend(["", "—", "", extra])
    return "\n".join(parts).strip()


def plan_update(name: str, description: Optional[str]) -> Optional[Tuple[str, str]]:
    if not in_netflix_subscription_group(name, description):
        return None
    new_name = build_title(name)
    new_desc = build_description(name, description)
    name_l = (name or "").lower()
    desc_l = (description or "").lower()
    stale = any(
        x in name_l
        for x in ("не шаринг", "не общий", "personal account", "(not ")
    )
    missing_devices = "планшет" not in desc_l or "тв" not in desc_l
    missing_title_platforms = "планшет" not in new_name or "тв" not in new_name.lower()
    if not stale and not missing_devices and not missing_title_platforms:
        if new_name == name and new_desc == (description or "").strip():
            return None
    return new_name, new_desc