"""Cliente HTTP mínimo (stdlib) con límites por dominio, reintentos y registro de uso.

Respeta los límites de las fuentes gratuitas: intervalo mínimo entre peticiones por dominio.
"""
from __future__ import annotations

import gzip
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from .. import config

log = logging.getLogger("rim.http")

# Intervalo mínimo (segundos) entre peticiones al mismo dominio.
MIN_INTERVAL = {
    "data.sec.gov": 0.15,       # SEC permite 10 req/s; vamos por debajo
    "www.sec.gov": 0.15,
    "query1.finance.yahoo.com": 0.6,
    "query2.finance.yahoo.com": 0.6,
    "stooq.com": 1.0,
    "fred.stlouisfed.org": 0.5,
    "data-api.ecb.europa.eu": 0.5,
    "news.google.com": 1.5,
}
DEFAULT_INTERVAL = 1.0
_last: dict[str, float] = {}
_lock = threading.Lock()
STATS: dict[str, dict] = {}


class FetchError(Exception):
    pass


def _throttle(host: str) -> None:
    with _lock:
        wait = _last.get(host, 0) + MIN_INTERVAL.get(host, DEFAULT_INTERVAL) - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[host] = time.monotonic()


def get(url: str, timeout: float = 20, headers: dict | None = None, retries: int = 2) -> bytes:
    if config.OFFLINE:
        raise FetchError("Modo sin conexión activo (RIM_OFFLINE=1)")
    host = urlparse(url).hostname or ""
    st = STATS.setdefault(host, {"ok": 0, "error": 0, "last_error": None, "last_ok": None})
    h = {"User-Agent": config.USER_AGENT, "Accept-Encoding": "gzip", "Accept": "*/*"}
    if headers:
        h.update(headers)
    err: Exception | None = None
    for attempt in range(retries + 1):
        _throttle(host)
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read(25 * 1024 * 1024)
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                st["ok"] += 1
                st["last_ok"] = time.strftime("%Y-%m-%d %H:%M:%S")
                return data
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (400, 401, 403, 404):
                break
            time.sleep(1.5 * (attempt + 1) + (5 if e.code == 429 else 0))
        except Exception as e:  # red, timeout
            err = e
            time.sleep(1.0 * (attempt + 1))
    st["error"] += 1
    st["last_error"] = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {err}"
    raise FetchError(f"{host}: {err}")


def get_json(url: str, **kw):
    return json.loads(get(url, **kw).decode("utf-8"))


def get_text(url: str, **kw) -> str:
    return get(url, **kw).decode("utf-8", errors="replace")
