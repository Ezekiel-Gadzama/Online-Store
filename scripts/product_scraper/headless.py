"""Headless-browser fetch via installed Chrome (works under danger-full-access)."""
from __future__ import annotations

import os
import subprocess
import tempfile

CHROME = os.environ.get(
    "CHROME_PATH", r"C:\Program Files\Google\Chrome\Application\chrome.exe"
)
DEFAULT_PROXY = os.environ.get("CHROME_PROXY", "http://127.0.0.1:8118")


def _oneshot_fetch(
    url: str,
    virtual_time_ms: int,
    timeout: float,
    proxy: str,
) -> str:
    udd = tempfile.mkdtemp(prefix="chrome_h_")
    cmd = [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-crashpad",
        "--disable-dev-shm-usage",
        "--disable-blink-features=AutomationControlled",
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        f"--proxy-server={proxy}",
        f"--user-data-dir={udd}",
        f"--virtual-time-budget={virtual_time_ms}",
        "--dump-dom",
        url,
    ]
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
            creationflags=0,
        )
        return r.stdout or ""
    except Exception as e:
        return f"__ERR__ {e}"
    finally:
        try:
            import shutil

            shutil.rmtree(udd, ignore_errors=True)
        except Exception:
            pass


def chrome_fetch(
    url: str,
    virtual_time_ms: int = 9000,
    timeout: float = 40,
    proxy: str | None = None,
) -> str:
    """Render ``url`` in headless Chrome and return the final DOM HTML.

    When ``CHROME_USE_DAEMON=1`` (default), reuses ``run_chrome_daemon.py`` on port
    9222 (AdGuard proxy 8118). Set ``CHROME_USE_DAEMON=0`` for one browser per URL.
    """
    proxy = proxy if proxy is not None else DEFAULT_PROXY
    if os.environ.get("CHROME_USE_DAEMON", "1") != "0":
        try:
            from chrome_daemon import daemon_fetch

            html = daemon_fetch(
                url,
                virtual_time_ms=virtual_time_ms,
                timeout=timeout,
                proxy=proxy or "",
            )
            if html and not html.startswith("__ERR__"):
                return html
        except ImportError:
            pass
        except Exception as e:
            err = f"__ERR__ {e}"
            if os.environ.get("CHROME_DAEMON_STRICT") == "1":
                return err
    if proxy is None:
        proxy = DEFAULT_PROXY
    return _oneshot_fetch(url, virtual_time_ms, timeout, proxy)


if __name__ == "__main__":
    h = chrome_fetch("https://example.com")
    print("example.com len:", len(h), "| has title:", "Example Domain" in h)