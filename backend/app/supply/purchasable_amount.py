"""Apply catalog ``purchasable_amount.supply_choice`` on a supplier PDP before Add to cart."""
from __future__ import annotations

from typing import Any

from app.supply.logging_util import log_event


def _choice_amount(spec: dict[str, Any] | None) -> tuple[float | None, str]:
    if not spec or not isinstance(spec, dict):
        return None, "EUR"
    sc = spec.get("supply_choice") if isinstance(spec.get("supply_choice"), dict) else spec
    raw = sc.get("amount")
    try:
        amt = float(raw) if raw is not None else None
    except (TypeError, ValueError):
        amt = None
    cur = str(sc.get("currency") or spec.get("currency") or "EUR").upper()
    return amt, cur


def apply_purchasable_amount(page, store_id: str, spec: dict[str, Any] | None) -> bool:
    """Pick preset tile or fill amount input. Returns True if nothing required or success."""
    amt, cur = _choice_amount(spec)
    if amt is None:
        return True
    sid = (store_id or "").lower()
    try:
        if sid == "recharge":
            return _recharge_amount(page, amt, cur)
        # Prefer a real pointer-event click on preset tiles: React Aria / similar
        # frameworks ignore JS el.click().
        try:
            pat = re.compile(rf"^{amt:g}\s*{re.escape(cur)}$", re.I)
            for role in ("radio", "button"):
                loc = page.get_by_role(role, name=pat)
                if loc.count() and loc.first.is_visible():
                    loc.first.scroll_into_view_if_needed(timeout=3000)
                    loc.first.click(timeout=5000)
                    page.wait_for_timeout(900)
                    log_event(f"purchasable_amount store={sid} amount={amt:g} {cur}")
                    return True
        except Exception:
            pass
        ok = page.evaluate(
            """({ amount, currency }) => {
              const wantNum = Number(amount);
              if (!Number.isFinite(wantNum)) return false;
              const visible = (el) => {
                const r = el.getBoundingClientRect();
                return r.width > 4 && r.height > 4;
              };
              const norm = (t) => (t || '').replace(/\\s+/g, ' ').trim();
              const cur = (currency || '').toUpperCase();
              const sym = cur === 'GBP' ? '£' : cur === 'USD' ? '$' : cur === 'BRL' ? 'R$' : cur === 'EUR' ? '€' : '';
              const labels = [
                `${sym}${wantNum}`,
                `${wantNum} ${cur}`,
                `${wantNum}${sym}`,
                String(wantNum),
                wantNum.toFixed(2),
              ].filter(Boolean);
              const tiles = [...document.querySelectorAll('button, [role="button"], label, a, li, span, div')]
                .filter(visible);
              for (const lab of labels) {
                for (const el of tiles) {
                  const t = norm(el.innerText);
                  if (!t || t.length > 40) continue;
                  if (t === lab || t.startsWith(lab + ' ') || t.startsWith(lab + '\\n')) {
                    el.scrollIntoView({ block: 'center' });
                    el.click();
                    return true;
                  }
                }
              }
              const inputs = [...document.querySelectorAll(
                'input[type="number"], input[type="text"], input[name*="amount" i], input[id*="amount" i], input[placeholder*="amount" i]'
              )].filter(visible);
              for (const inp of inputs) {
                inp.scrollIntoView({ block: 'center' });
                inp.focus();
                inp.value = String(wantNum);
                inp.dispatchEvent(new Event('input', { bubbles: true }));
                inp.dispatchEvent(new Event('change', { bubbles: true }));
                return true;
              }
              const sel = document.querySelector('select');
              if (sel) {
                for (const opt of sel.options) {
                  if (norm(opt.text).includes(String(wantNum))) {
                    sel.value = opt.value;
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                    return true;
                  }
                }
              }
              return false;
            }""",
            {"amount": amt, "currency": cur},
        )
        if ok:
            log_event(f"purchasable_amount store={sid} amount={amt:g} {cur}")
            page.wait_for_timeout(800)
            return True
        log_event(f"purchasable_amount store={sid} no_match amount={amt:g} {cur}")
        return False
    except Exception as exc:
        log_event(f"purchasable_amount store={sid} error={type(exc).__name__}")
        return False


def _recharge_amount(page, amount: float, currency: str) -> bool:
    """Recharge tiles are often EUR-labelled; honour supply_choice currency when possible."""
    cur = currency.upper()
    want = float(amount)
    # Recharge denomination tiles are React Aria radios; a JS el.click() does NOT
    # toggle them. Use a native (pointer-event) click and verify the selection.
    try:
        name_re = re.compile(rf"^{want:g}\s*{re.escape(cur)}$", re.I)
        radio = page.get_by_role("radio", name=name_re)
        if radio.count() and radio.first.is_visible():
            radio.first.scroll_into_view_if_needed(timeout=3000)
            radio.first.click(timeout=5000)
            page.wait_for_timeout(1000)
            if (radio.first.get_attribute("aria-checked") or "").lower() == "true":
                log_event(f"recharge denomination picked={want:g} {cur}")
                return True
    except Exception:
        pass
    try:
        picked = page.evaluate(
            """({ amount, currency }) => {
              const visible = (el) => {
                const box = el.getBoundingClientRect();
                return box.width > 2 && box.height > 2;
              };
              const want = Number(amount);
              const cur = (currency || 'EUR').toUpperCase();
              const tiles = [...document.querySelectorAll("button, [role='button']")].filter(visible);
              const options = [];
              for (const el of tiles) {
                const t = (el.innerText || "").replace(/\\s+/g, " ").trim();
                let m = t.match(new RegExp(`^(${want})\\\\s*${cur}\\\\b`, 'i'));
                if (m) { options.push({ pri: 0, el }); continue; }
                m = t.match(new RegExp(`^(${want})\\\\s*EUR\\\\b`, 'i'));
                if (m) options.push({ pri: 1, el });
                else {
                  m = t.match(/^(\\d+)\\s*EUR\\b/i);
                  if (m) options.push({ pri: 2 + parseInt(m[1], 10), el: null, eur: parseInt(m[1], 10) });
                }
              }
              const exact = options.filter(o => o.el && o.pri < 2);
              if (exact.length) {
                exact.sort((a,b)=>a.pri-b.pri);
                exact[0].el.scrollIntoView({ block: 'center' });
                exact[0].el.click();
                return want;
              }
              const eurOpts = options.filter(o => o.el === null && o.eur != null);
              eurOpts.sort((a,b)=>a.eur-b.eur);
              if (eurOpts.length && cur !== 'GBP') {
                const hit = eurOpts.find(o => o.eur >= want) || eurOpts[0];
                const el = tiles.find(t => (t.innerText||'').includes(hit.eur + ' EUR'));
                if (el) { el.click(); return hit.eur; }
              }
              return null;
            }""",
            {"amount": amount, "currency": cur},
        )
    except Exception:
        return False
    if picked:
        log_event(f"recharge denomination picked={picked} wanted={amount:g} {cur}")
        page.wait_for_timeout(900)
        return True
    return False


def spec_from_offer(offer: dict[str, Any] | None) -> dict[str, Any] | None:
    if not offer:
        return None
    pa = offer.get("purchasable_amount")
    return pa if isinstance(pa, dict) else None