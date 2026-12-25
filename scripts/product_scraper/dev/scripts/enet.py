"""Eneba scraping utilities: proxied HTML fetch + Apollo-state parsing."""
import urllib.request, urllib.parse, ssl, json, re, base64, time

ctx = ssl._create_unverified_context()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

AO = "https://api.allorigins.win/get?url="


def http_get(url, timeout=40, headers=None):
    req = urllib.request.Request(url, headers=headers or UA)
    r = urllib.request.urlopen(req, timeout=timeout, context=ctx)
    return r.read()


def ao_get(url, timeout=120, tries=3):
    """Fetch a page through allorigins /get (returns decoded HTML text)."""
    target = AO + urllib.parse.quote(url, safe="")
    last = None
    for i in range(tries):
        try:
            raw = http_get(target, timeout=timeout, headers={**UA, "Accept": "application/json"})
            j = json.loads(raw.decode("utf-8", "ignore"))
            c = j.get("contents", "")
            if isinstance(c, str):
                # allorigins sometimes returns base64, sometimes raw text
                if re.fullmatch(r"[A-Za-z0-9+/=\s]*", c[:300]) and len(c) > 500:
                    try:
                        c = base64.b64decode(c).decode("utf-8", "ignore")
                    except Exception:
                        pass
                return c
            return ""
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"ao_get failed for {url}: {last}")


def extract_apollo(html):
    m = re.search(r'<script id="__APOLLO_STATE__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except Exception:
        return None


def find_products_in_apollo(apollo):
    """Return list of {slug, ...} from an Apollo state (listing or detail)."""
    out = {}
    for k, v in apollo.items():
        if k.startswith("Product::") and isinstance(v, dict) and "slug" in v:
            out[v["slug"]] = v
    return out
