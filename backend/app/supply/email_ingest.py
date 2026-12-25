"""Read digital-key mail from the business Gmail inbox (IMAP)."""
from __future__ import annotations

import email
import html as _html
import imaplib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.header import decode_header
from email.utils import parsedate_to_datetime

from app.config import settings

_KEY_RE = re.compile(
    r"\b([A-Z0-9]{4,6}(?:[- ][A-Z0-9]{4,6}){2,6})\b|\b([A-Z0-9]{16,25})\b",
    re.I,
)
_SUPPLIER_HINTS = re.compile(
    r"eneba|mmoga|instant[- ]gaming|offgamers|startselect|cdkeys|cjs|kinguin|"
    r"g2a|gamivo|difmark|hrk|nuuvem|seagm|play-asia|recharge|driffle|loaded",
    re.I,
)


_URL_RE = re.compile(r"https://[^\s<>\"']+", re.I)


@dataclass
class ParsedKeyMail:
    codes: list[str]
    extras: list[str] = field(default_factory=list)
    supplier_order_ref: str | None = None
    subject: str = ""
    raw_text: str = ""
    store_id: str = "generic"
    reveal_url: str | None = None


def extract_reveal_links(text: str) -> list[str]:
    found: list[str] = []
    for raw in _URL_RE.findall(text or ""):
        link = _html.unescape(raw).rstrip(").,;]")
        # The mail often glues a "rate this purchase" suffix onto the redeem
        # link; drop it so we open the key page, not the review page.
        if link.lower().endswith("/rate"):
            link = link[: -len("/rate")]
        low = link.lower()
        if "eneba.com" not in low:
            continue
        if any(low.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".css", ".js")):
            continue
        if link not in found:
            found.append(link)
    return found[:5]


def _decode(value: str | None) -> str:
    if not value:
        return ""
    parts = []
    for chunk, enc in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def extract_codes(text: str) -> list[str]:
    found: list[str] = []
    for match in _KEY_RE.finditer(text or ""):
        code = (match.group(1) or match.group(2) or "").strip()
        code = re.sub(r"\s+", "-", code)
        if len(code.replace("-", "")) < 12:
            continue
        # Dash-grouped words such as "real-human-being" match the shape but are
        # not keys; every real key carries at least one digit.
        if not any(ch.isdigit() for ch in code):
            continue
        if code not in found:
            found.append(code)
    return found[:8]


class BaseEmailParser:
    store_id: str = "generic"
    from_domains: tuple[str, ...] = ()

    def matches(self, from_addr: str, subject: str) -> bool:
        blob = f"{from_addr} {subject}".lower()
        return any(d in blob for d in self.from_domains) or self.store_id in blob

    def parse(self, subject: str, body: str, from_addr: str = "") -> ParsedKeyMail | None:
        codes = extract_codes(body)
        links = extract_reveal_links(body) if self.store_id == "eneba" else []
        if not codes and not links:
            return None
        extras = []
        for line in body.splitlines():
            line = line.strip()
            if not line or _SUPPLIER_HINTS.search(line):
                continue
            if any(k in line.lower() for k in ("pin", "serial", "password", "login", "expires", "redeem")):
                extras.append(line[:300])
        ref = None
        m = re.search(r"#\s*(o-[a-z0-9]{3,})", subject, re.I)
        if m:
            ref = m.group(1).lower()
        if not ref:
            m = re.search(r"order\s*(?:id|#|number)?\s*[:#]?\s*([A-Z0-9-]{5,})", body, re.I)
            if m:
                ref = m.group(1)
        return ParsedKeyMail(
            codes=codes,
            extras=extras[:12],
            supplier_order_ref=ref,
            subject=subject,
            raw_text=body[:8000],
            reveal_url=links[0] if links else None,
        )


class EnebaEmailParser(BaseEmailParser):
    store_id = "eneba"
    from_domains = ("eneba.com",)


PARSERS: list[BaseEmailParser] = [
    EnebaEmailParser(),
    BaseEmailParser(),
]


def _plain_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        chunks = []
        html_chunks = []
        for part in msg.walk():
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            if part.get_content_type() == "text/plain":
                chunks.append(text)
            elif part.get_content_type() == "text/html":
                html_chunks.append(re.sub(r"<[^>]+>", " ", text))
        if chunks:
            return "\n".join(chunks)
        return "\n".join(html_chunks)
    payload = msg.get_payload(decode=True) or b""
    return payload.decode(msg.get_content_charset() or "utf-8", errors="replace")


def _fetch_mailbox(user: str, password: str, limit: int, since: datetime | None) -> list[ParsedKeyMail]:
    out: list[ParsedKeyMail] = []
    imap = imaplib.IMAP4_SSL(settings.FULFILLMENT_GMAIL_IMAP_HOST)
    try:
        imap.login(user, password)
        imap.select("INBOX")
        typ, data = imap.search(None, "UNSEEN")
        ids = (data[0] or b"").split()
        if since is not None:
            day = since.strftime("%d-%b-%Y")
            typ, data = imap.search(None, f"(SINCE {day})")
            ids = list(dict.fromkeys(ids + (data[0] or b"").split()))
        elif not ids:
            typ, data = imap.search(None, "ALL")
            ids = (data[0] or b"").split()[-limit:]
        for mid in ids[-limit:]:
            typ, msg_data = imap.fetch(mid, "(RFC822)")
            if typ != "OK" or not msg_data or not msg_data[0]:
                continue
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)
            subject = _decode(msg.get("Subject"))
            from_addr = _decode(msg.get("From"))
            if since is not None:
                try:
                    when = parsedate_to_datetime(msg.get("Date"))
                except Exception:
                    when = None
                if when is not None:
                    start = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
                    if when.tzinfo is None:
                        when = when.replace(tzinfo=timezone.utc)
                    if when < start:
                        continue
            body = _plain_body(msg)
            # Include anchor hrefs too: buttons like "Product details" hold the
            # redeem link in href, not in the visible text.
            for part in msg.walk():
                if part.get_content_type() != "text/html":
                    continue
                try:
                    h = (part.get_payload(decode=True) or b"").decode(
                        part.get_content_charset() or "utf-8", "replace"
                    )
                    body += "\n" + " ".join(
                        _html.unescape(x) for x in re.findall(r'href="([^"]+)"', h)
                    )
                except Exception:
                    continue
            for parser in PARSERS:
                if not parser.matches(from_addr, subject) and parser is not PARSERS[-1]:
                    continue
                parsed = parser.parse(subject, body, from_addr)
                if parsed:
                    parsed.store_id = parser.store_id
                    out.append(parsed)
                    break
    finally:
        try:
            imap.logout()
        except Exception:
            pass
    return out


def fetch_recent_key_mails(limit: int = 25, since: datetime | None = None) -> list[ParsedKeyMail]:
    """Read key mail from the primary mailbox, then fall back to the second mailbox."""
    primary_user = (settings.FULFILLMENT_GMAIL_ADDRESS or "").strip()
    primary_pw = (settings.FULFILLMENT_GMAIL_APP_PASSWORD or "").replace(" ", "")
    out: list[ParsedKeyMail] = []
    if primary_pw and primary_user:
        try:
            out = _fetch_mailbox(primary_user, primary_pw, limit, since)
        except Exception:
            out = []
    if not out:
        fallback_user = (settings.FULFILLMENT_FALLBACK_GMAIL_ADDRESS or "").strip()
        fallback_pw = (settings.FULFILLMENT_FALLBACK_GMAIL_APP_PASSWORD or "").replace(" ", "")
        if fallback_pw:
            try:
                out = _fetch_mailbox(fallback_user, fallback_pw, limit, since)
            except Exception:
                out = []
    return out
