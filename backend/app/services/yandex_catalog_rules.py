"""Yandex Market product-card rules learned from live store work.

See .cursor/rules/yandex-product-cards.mdc for the full narrative. Keep the
constants and helpers here so backend scripts and services share one source of
truth (category ids, characteristic ids, image limits, pricing markup).
"""
from __future__ import annotations

from typing import Optional, Tuple

# --- Category characteristics (Yandex Partner API) -------------------------
# 45130897 is «Разработчик» (developer), NOT «Издатель» (publisher).
DEVELOPER_PARAM_ID = 45130897
# «Издатель в России» — this is the required «Издатель» characteristic for new
# video-game cards (category 70301474).
PUBLISHER_RU_PARAM_ID = 45130831
# «Игровая серия» — NOT the brand. Brand/manufacturer goes in offer.vendor.
SERIES_PARAM_ID = 45130731
DIGITAL_DELIVERY_PARAM_ID = 74564481
DIGITAL_DELIVERY_EMAIL_VALUE_ID = 74564487
DELIVERY_TYPE_PARAM_ID = 37693330
DELIVERY_TYPE_ELECTRONIC_KEY = 39982970

# --- Leaf categories (POST /v2/categories/tree) ----------------------------
CATEGORY_VIDEO_GAMES = 70301474           # Видеоигры в электронном формате
CATEGORY_SOFTWARE = 70167260              # Программы в электронном формате
CATEGORY_GIFT_CERTIFICATES = 989939       # Цифровые и подарочные сертификаты
CATEGORY_APPSTORE_CARDS = 76748492        # Карты оплаты для магазинов приложений
CATEGORY_ONLINE_SUBSCRIPTIONS = 76750224  # Онлайн-подписки
CATEGORY_CONSOLE_CARDS = 76746760         # Карты оплаты для игровых приставок
CATEGORY_GAME_CURRENCY = 76745028         # Игровая валюта
CATEGORY_GAME_CONSOLES = 91122            # Приставки игровые (hardware)

# --- Image rules -----------------------------------------------------------
# Yandex rejects pictures smaller than 200x200 px on either side
# ("Failed to load 1 picture. We accept photos with an aspect ratio of
# 200x200 pixels"). Wordmark logos are usually too short -> use a bigger
# (e.g. 1920px-wide) or square version.
IMAGE_MIN_WIDTH = 200
IMAGE_MIN_HEIGHT = 200

# --- Pricing ---------------------------------------------------------------
# Source listing price -> RUB conversion, then +50% as our selling price.
SELLING_PRICE_MARKUP = 1.5


def selling_price_rub(source_amount: float, rate_to_rub: float, *, markup: float = SELLING_PRICE_MARKUP) -> float:
    """Our RUR selling price: convert the source price to RUB and add 50%."""
    return round(float(source_amount) * float(rate_to_rub) * float(markup), 2)


def infer_digital_category(name: Optional[str], source_url: str = "", catalog_source: str = "") -> int:
    """Pick the most suitable Yandex leaf category for a digital product.

    Do not dump everything into CATEGORY_VIDEO_GAMES: gift cards, software,
    subscriptions and game currency have their own categories.
    """
    text = " ".join(str(x or "") for x in (name, source_url, catalog_source)).lower()

    # App-store payment cards (Google Play, iTunes/App Store gift cards).
    if any(k in text for k in ("google play", "itunes", "app store", "apple store")):
        return CATEGORY_APPSTORE_CARDS
    # Game currency / in-game tokens.
    if any(k in text for k in ("tokens", "minecoins", "robux", "game currency", "игровая валюта", "crystals")):
        return CATEGORY_GAME_CURRENCY
    # Software / licenses.
    if any(
        k in text
        for k in (
            "capcut",
            "parallels",
            "office 365",
            "coreldraw",
            "software",
            "программ",
            "windows 11",
            "windows 10",
        )
    ):
        return CATEGORY_SOFTWARE
    # Online subscriptions / memberships.
    if any(
        k in text
        for k in (
            "subscription",
            "подписк",
            "discord nitro",
            "nitro",
            "apple arcade",
            "spotify",
            "netflix premium",
            "quillbot",
            "yandex plus",
            "яндекс плюс",
            "trial",
        )
    ):
        return CATEGORY_ONLINE_SUBSCRIPTIONS
    # Gift cards / certificates (also covers Steam Wallet).
    if any(k in text for k in ("gift card", "giftcard", "wallet", "voucher", "сертификат", "подарочная карта")):
        return CATEGORY_GIFT_CERTIFICATES
    # Console-store top-up cards (not individual games).
    if any(k in text for k in ("xbox live", "game pass", "playstation plus", "psn", "eshop card")):
        return CATEGORY_CONSOLE_CARDS
    # Default: a game/key.
    return CATEGORY_VIDEO_GAMES


def image_dimensions(data: bytes) -> Optional[Tuple[int, int]]:
    """Best-effort (width, height) read from PNG/JPEG/GIF/WEBP bytes."""
    if not data or len(data) < 10:
        return None
    # PNG
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    # GIF
    if data[:3] == b"GIF" and len(data) >= 10:
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    # JPEG
    if data[:2] == b"\xff\xd8":
        i, n = 2, len(data)
        while i + 4 <= n:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0xD9) or marker == 0x01 or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            if i + 4 > n:
                break
            seg_len = int.from_bytes(data[i + 2 : i + 4], "big")
            if seg_len < 2:
                break
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                if i + 9 <= n:
                    h = int.from_bytes(data[i + 5 : i + 7], "big")
                    w = int.from_bytes(data[i + 7 : i + 9], "big")
                    return w, h
                break
            i += 2 + seg_len
        return None
    # WEBP
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        try:
            if chunk == b"VP8 " and len(data) >= 30:
                return (
                    int.from_bytes(data[26:28], "little") & 0x3FFF,
                    int.from_bytes(data[28:30], "little") & 0x3FFF,
                )
            if chunk == b"VP8L" and len(data) >= 25:
                bits = int.from_bytes(data[21:25], "little")
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if chunk == b"VP8X" and len(data) >= 30:
                return (
                    int.from_bytes(data[24:27], "little") + 1,
                    int.from_bytes(data[27:30], "little") + 1,
                )
        except Exception:
            return None
    return None


def image_meets_min_size(data: bytes) -> bool:
    """True when the image is at least 200x200 px (or size can't be parsed)."""
    dims = image_dimensions(data)
    if dims is None:
        return True
    w, h = dims
    return w >= IMAGE_MIN_WIDTH and h >= IMAGE_MIN_HEIGHT
