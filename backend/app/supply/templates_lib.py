"""Product-family buyer slips and staff runbooks. Shared text, overridden per family."""
from __future__ import annotations

import re

FAMILIES: dict[str, dict[str, str]] = {
    "steam": {
        "name": "Steam key",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<p>How to activate on Steam:</p>"
            "<ol>"
            "<li>Open the Steam client and sign in.</li>"
            "<li>Open Games → Activate a Product on Steam.</li>"
            "<li>Enter the code from this message and confirm.</li>"
            "<li>The game appears in your library. Install it from there.</li>"
            "</ol>"
            "<p>The code is for the platform and region stated on the product page. "
            "Use it on your own account. Do not share it.</p>"
        ),
        "staff": (
            "## Purchase\n"
            "Buy the cheapest matching Steam key from the ranked supply links. "
            "Prefer wallet balance, then card. If the bank asks for 3-D Secure, pause and approve, then resume the job.\n\n"
            "## Activation (customer)\n"
            "Steam → Games → Activate a Product on Steam → paste the code.\n"
        ),
    },
    "xbox": {
        "name": "Xbox / Microsoft code",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<p>How to redeem:</p>"
            "<ol>"
            "<li>Open https://redeem.microsoft.com or the Microsoft Store on your console.</li>"
            "<li>Sign in with the Microsoft account that should own the game.</li>"
            "<li>Enter the 25-character code and confirm.</li>"
            "</ol>"
            "<p>Region and platform must match the product page.</p>"
        ),
        "staff": (
            "## Purchase\nBuy the matching Xbox / Microsoft code from the cheapest in-stock link.\n\n"
            "## Activation\nredeem.microsoft.com or console Microsoft Store → Redeem.\n"
        ),
    },
    "playstation": {
        "name": "PlayStation code",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<ol>"
            "<li>On the console open PlayStation Store → Redeem Codes, or use the account management site.</li>"
            "<li>Sign in to the account that should own the content.</li>"
            "<li>Enter the code exactly as shown.</li>"
            "</ol>"
        ),
        "staff": "## Purchase\nCheapest matching PSN code.\n\n## Activation\nPlayStation Store → Redeem Codes.\n",
    },
    "nintendo": {
        "name": "Nintendo code",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<ol><li>Open Nintendo eShop on the console.</li>"
            "<li>Choose Enter Code and sign in.</li>"
            "<li>Enter the code from this message.</li></ol>"
        ),
        "staff": "## Purchase\nCheapest matching Nintendo code.\n\n## Activation\nNintendo eShop → Enter Code.\n",
    },
    "epic": {
        "name": "Epic Games code",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<ol><li>Open the Epic Games Launcher and sign in.</li>"
            "<li>Open your account menu → Redeem Code.</li>"
            "<li>Paste the code and confirm.</li></ol>"
        ),
        "staff": "## Purchase\nCheapest Epic code.\n\n## Activation\nEpic Launcher → Redeem Code.\n",
    },
    "gift_card": {
        "name": "Gift card",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<p>Redeem the code in the store named on the product page "
            "(Google Play, Apple, Steam wallet, or the brand printed with the product). "
            "Enter the code in that store’s redeem or gift-card field while signed in. "
            "Use the region stated on the product page.</p>"
        ),
        "staff": "## Purchase\nMatch denomination and region. Do not buy a different amount.\n\n"
        "## Activation\nOfficial redeem page for that brand and region.\n",
    },
    "subscription": {
        "name": "Subscription",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<p>Sign in to the service account that should receive the time. "
            "Redeem the code in that service’s redeem or gift section. "
            "The length and region are the ones on the product page.</p>"
        ),
        "staff": "## Purchase\nMatch plan length and region.\n\n## Activation\nService account → redeem code.\n",
    },
    "software": {
        "name": "Software license",
        "slip": (
            "<p>Thank you for your order.</p>"
            "<ol><li>Install the software from the publisher’s official site if you do not have it.</li>"
            "<li>Open activation or license inside the app, or the publisher account page.</li>"
            "<li>Enter the code from this message.</li></ol>"
        ),
        "staff": "## Purchase\nCheapest matching license edition.\n\n## Activation\nPublisher app or account → enter key.\n",
    },
}


def family_for_product(product) -> str:
    blob = " ".join(
        filter(
            None,
            [
                getattr(product, "yandex_platform", None),
                getattr(product, "name", None),
                getattr(product, "certificate_type", None),
            ],
        )
    ).lower()
    if "xbox" in blob or "microsoft" in blob:
        return "xbox"
    if "playstation" in blob or "ps4" in blob or "ps5" in blob:
        return "playstation"
    if "nintendo" in blob or "switch" in blob:
        return "nintendo"
    if "epic" in blob:
        return "epic"
    if "gift" in blob or "voucher" in blob or "wallet" in blob:
        return "gift_card"
    if "subscription" in blob or "month" in blob:
        return "subscription"
    if "steam" in blob or "pc" in blob:
        return "steam"
    return "software"


SUPPLIER_STRIP = (
    "eneba",
    "mmoga",
    "instant gaming",
    "instant-gaming",
    "offgamers",
    "startselect",
    "cdkeys",
    "cjs-cdkeys",
    "kinguin",
    "g2a",
    "gamivo",
    "difmark",
    "hrkgame",
    "nuuvem",
    "seagm",
    "play-asia",
    "recharge.com",
    "driffle",
    "gameflip",
)


def strip_supplier_mentions(html: str) -> str:
    text = html or ""
    for name in SUPPLIER_STRIP:
        text = text.replace(name, "").replace(name.title(), "").replace(name.upper(), "")
    return text


_KEY_TOKEN = re.compile(r"\{(key|keys|code|ключ)\}", re.IGNORECASE)
_EXTRA_TOKEN = re.compile(r"\{(extra|extras)\}", re.IGNORECASE)


def fill_activation_template(
    body: str,
    codes: list[str] | None = None,
    extras: list[str] | None = None,
) -> tuple[str | None, str | None]:
    """Fill an activation template. Returns (slip, error). An error means do not send."""
    text = body or ""
    if not text.strip():
        return None, "activation template body is empty"
    real_codes = [str(c).strip() for c in (codes or []) if c and str(c).strip()]
    if _KEY_TOKEN.search(text) and not real_codes:
        return None, "activation template still has an unfilled key placeholder"
    clean_extras: list[str] = []
    for line in extras or []:
        raw = (line or "").strip()
        if not raw:
            continue
        low = raw.lower()
        if any(name in low for name in SUPPLIER_STRIP):
            continue
        clean_extras.append(raw)
    extra_text = "\n".join(clean_extras)
    one_key = real_codes[0] if len(real_codes) == 1 else ", ".join(real_codes)
    many_keys = "\n".join(real_codes)

    def _key(match: re.Match) -> str:
        if match.group(1).lower() == "keys":
            return many_keys
        return one_key

    filled = _KEY_TOKEN.sub(_key, text)
    if extra_text:
        filled = _EXTRA_TOKEN.sub(extra_text, filled)
    else:
        filled = strip_unfilled_extra_placeholders(filled)
    if _KEY_TOKEN.search(filled):
        return None, "activation template still has an unfilled key placeholder"
    return strip_supplier_mentions(filled), None


def strip_unfilled_extra_placeholders(body: str) -> str:
    """Drop {extra}/{extras} tokens and lines that only contained them (export / empty fill)."""
    if not body:
        return ""
    lines: list[str] = []
    for line in body.splitlines():
        if not _EXTRA_TOKEN.search(line):
            lines.append(line.rstrip())
            continue
        cleaned = _EXTRA_TOKEN.sub("", line).rstrip()
        if cleaned:
            lines.append(cleaned)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def build_buyer_slip(family: str, extras: list[str] | None = None) -> str:
    spec = FAMILIES.get(family) or FAMILIES["software"]
    parts = [spec["slip"]]
    clean_extras = []
    for line in extras or []:
        low = line.lower()
        if any(s in low for s in SUPPLIER_STRIP):
            continue
        clean_extras.append(line)
    if clean_extras:
        items = "".join(f"<li>{line}</li>" for line in clean_extras[:8])
        parts.append(f"<p>Additional details for this code:</p><ul>{items}</ul>")
    return strip_supplier_mentions("".join(parts))
