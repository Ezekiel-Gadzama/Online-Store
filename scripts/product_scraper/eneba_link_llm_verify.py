"""Optional Ollama verification for borderline Eneba link matches."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:7b"


def ollama_base_url() -> str:
    return (os.environ.get("ENEBA_LINK_LLM_URL") or DEFAULT_OLLAMA_URL).rstrip("/")


def ollama_model() -> str:
    return (os.environ.get("ENEBA_LINK_LLM_MODEL") or DEFAULT_MODEL).strip()


def llm_verify_enabled() -> bool:
    v = os.environ.get("ENEBA_LINK_LLM_VERIFY", "").strip().lower()
    return v in ("1", "true", "yes", "on")


def catalog_row_summary(doc: dict) -> str:
    parts = [
        f"name={doc.get('name') or ''}",
        f"game={doc.get('game') or ''}",
        f"platform={doc.get('platform') or ''}",
        f"region={doc.get('region') or doc.get('activation_country') or ''}",
        f"unique_key={doc.get('unique_key') or ''}",
        f"fulfillment={doc.get('fulfillment') or ''}",
    ]
    return "; ".join(parts)


def _extract_json_obj(text: str) -> dict | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{[^{}]*\"match\"[^{}]*\}", text, re.I | re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            pass
    return None


def _ollama_request(prompt: str, *, model: str, base_url: str, timeout: float = 120.0) -> str:
    payload_chat = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "format": "json",
    }
    chat_url = f"{base_url}/api/chat"
    try:
        body = json.dumps(payload_chat).encode("utf-8")
        req = urllib.request.Request(
            chat_url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        msg = data.get("message") or {}
        content = msg.get("content") or ""
        if content.strip():
            return content
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
        pass

    payload_gen = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
    }
    gen_url = f"{base_url}/api/generate"
    body = json.dumps(payload_gen).encode("utf-8")
    req = urllib.request.Request(
        gen_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data.get("response") or "").strip()


def llm_pick_match(
    doc: dict,
    candidates: list[dict],
    *,
    model: str | None = None,
    base_url: str | None = None,
) -> tuple[bool, str]:
    """
    Ask local Ollama which Eneba listing matches the catalog row.

    ``candidates`` items: ``slug``, ``name``, optional ``price`` (USD float).
    Returns ``(True, slug)`` or ``(False, "")``.
    """
    if not candidates:
        return False, ""
    model = model or ollama_model()
    base_url = (base_url or ollama_base_url()).rstrip("/")
    lines = [catalog_row_summary(doc), "", "Eneba search candidates:"]
    for i, c in enumerate(candidates[:5], 1):
        price = c.get("price")
        price_s = f"{price:.2f} USD" if isinstance(price, (int, float)) else "?"
        lines.append(f'{i}. slug={c.get("slug")} name={c.get("name")} price={price_s}')
    lines.append(
        'Reply with JSON only: {"match": true|false, "slug": "<eneba slug or empty>"}. '
        "Pick at most one candidate that is the same product (region, denomination, brand)."
    )
    prompt = "\n".join(lines)
    try:
        raw = _ollama_request(prompt, model=model, base_url=base_url)
    except Exception:
        return False, ""
    obj = _extract_json_obj(raw)
    if not obj:
        return False, ""
    if not obj.get("match"):
        return False, ""
    slug = str(obj.get("slug") or "").strip().strip("/")
    if not slug:
        return False, ""
    valid = {str(c.get("slug") or "") for c in candidates[:5]}
    if slug not in valid:
        return False, ""
    return True, slug