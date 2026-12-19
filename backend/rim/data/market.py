"""Cotizaciones, históricos y dividendos de fuentes gratuitas.

Fuente principal: endpoint público de gráficos de Yahoo Finance (no oficial; uso personal, sin clave).
Contraste: Stooq (CSV público). Si discrepan > umbral se genera una alerta. Nada se inventa: si no hay
dato, la interfaz lo muestra como no disponible.
"""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone
from urllib.parse import quote

from .. import db
from ..audit import now_iso
from .http import FetchError, get_json, get_text

log = logging.getLogger("rim.market")

RANGES = {"1d": ("1d", "5m"), "1w": ("5d", "30m"), "1m": ("1mo", "1d"), "6m": ("6mo", "1d"),
          "1y": ("1y", "1d"), "5y": ("5y", "1wk"), "max": ("max", "1mo")}


def symbol_for(ticker: str) -> str:
    r = db.q1("SELECT yahoo_symbol FROM instruments WHERE ticker=?", (ticker,))
    return (r and r["yahoo_symbol"]) or ticker


def yahoo_chart(symbol: str, rng: str = "1y", interval: str = "1d", events: bool = False) -> dict:
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol)}?range={rng}&interval={interval}"
           + ("&events=div%2Csplit" if events else "") + "&includePrePost=false")
    data = get_json(url)
    res = (data.get("chart") or {}).get("result")
    if not res:
        err = (data.get("chart") or {}).get("error")
        raise FetchError(f"Yahoo sin datos para {symbol}: {err}")
    r = res[0]
    meta = r.get("meta", {})
    ts = r.get("timestamp") or []
    closes = ((r.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    pts = []
    for t, c in zip(ts, closes):
        if c is not None:
            pts.append((datetime.fromtimestamp(t, tz=timezone.utc).isoformat(), float(c)))
    divs = []
    for d in ((r.get("events") or {}).get("dividends") or {}).values():
        divs.append((datetime.fromtimestamp(d["date"], tz=timezone.utc).date().isoformat(), float(d["amount"])))
    splits = []
    for sp in ((r.get("events") or {}).get("splits") or {}).values():
        try:
            num, den = float(sp["numerator"]), float(sp["denominator"])
            if num > 0 and den > 0 and num != den:
                splits.append((datetime.fromtimestamp(sp["date"], tz=timezone.utc).date().isoformat(), num / den))
        except (KeyError, TypeError, ValueError):
            continue
    return {"meta": meta, "points": pts, "dividends": sorted(divs), "splits": sorted(splits), "currency": meta.get("currency"),
            "name": meta.get("longName") or meta.get("shortName"), "exchange": meta.get("fullExchangeName")}


_STOOQ_OFF_UNTIL = 0.0  # cortacircuitos: si Stooq rechaza el acceso, no insistir durante unas horas


def stooq_quote(symbol: str) -> float | None:
    """Precio de contraste. Stooq usa sufijos (.us, .de, .uk...).

    Nota (dic. 2026): Stooq ha empezado a exigir verificación JavaScript a clientes automáticos; si falla,
    se desactiva el contraste 6 h y la cotización queda marcada «sin contraste» (no se inventa).
    """
    global _STOOQ_OFF_UNTIL
    import time
    if time.time() < _STOOQ_OFF_UNTIL:
        return None
    s = symbol.lower()
    if "." not in s:
        s += ".us"
    else:
        base, suf = s.rsplit(".", 1)
        s = base + "." + {"as": "nl", "l": "uk", "pa": "fr", "mc": "es", "mi": "it", "de": "de"}.get(suf, suf)
    try:
        txt = get_text(f"https://stooq.com/q/l/?s={quote(s)}&f=sd2t2ohlcv&h&e=csv", retries=0)
    except FetchError:
        _STOOQ_OFF_UNTIL = time.time() + 6 * 3600
        raise
    if txt.lstrip().startswith("<"):
        _STOOQ_OFF_UNTIL = time.time() + 6 * 3600
        raise FetchError("Stooq exige verificación de navegador: contraste no disponible")
    rows = list(csv.DictReader(io.StringIO(txt)))
    if rows and rows[0].get("Close") not in (None, "", "N/D"):
        return float(rows[0]["Close"])
    return None


def refresh_quote(ticker: str, cross_check: bool = True) -> dict:
    sym = symbol_for(ticker)
    ch = yahoo_chart(sym, "5d", "1d")
    meta = ch["meta"]
    price = meta.get("regularMarketPrice")
    if price is None:
        raise FetchError(f"Sin precio para {ticker}")
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    pts = ch["points"]
    if len(pts) >= 2:
        prev = pts[-2][1]
    ccy = meta.get("currency")
    check_price = check_diff = None
    check_src = None
    if cross_check:
        try:
            cp = stooq_quote(sym)
            if cp:
                check_price, check_src = cp, "stooq"
                check_diff = abs(cp / price - 1)
        except Exception as e:  # el contraste es opcional
            log.info("Contraste no disponible para %s: %s", ticker, e)
    ts = datetime.fromtimestamp(meta.get("regularMarketTime", 0), tz=timezone.utc).isoformat() if meta.get("regularMarketTime") else now_iso()
    db.run("""INSERT INTO quotes(ticker,price,prev_close,currency,ts,source,check_source,check_price,check_diff_pct)
              VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(ticker) DO UPDATE SET price=excluded.price,
              prev_close=excluded.prev_close,currency=excluded.currency,ts=excluded.ts,source=excluded.source,
              check_source=excluded.check_source,check_price=excluded.check_price,check_diff_pct=excluded.check_diff_pct""",
           (ticker, float(price), prev, ccy, ts, "Yahoo Finance (chart)", check_src, check_price, check_diff))
    inst = db.q1("SELECT * FROM instruments WHERE ticker=?", (ticker,))
    if inst:
        db.run("UPDATE instruments SET currency=COALESCE(?,currency), name=COALESCE(name,?), exchange=COALESCE(exchange,?) WHERE ticker=?",
               (ccy, ch.get("name"), ch.get("exchange"), ticker))
    return {"ticker": ticker, "price": price, "currency": ccy, "check_price": check_price, "check_diff_pct": check_diff}


def refresh_history(ticker: str, rng: str = "max") -> int:
    """Históricos: diario de los últimos 10 años y mensual antes (Yahoo solo da diario hasta 10 años)."""
    sym = symbol_for(ticker)
    ch = yahoo_chart(sym, "10y" if rng == "max" else rng, "1d", events=True)
    points = list(ch["points"])
    if rng == "max" and points:
        first = points[0][0][:10]
        try:
            old = yahoo_chart(sym, "max", "1mo", events=True)
            points = [p for p in old["points"] if p[0][:10] < first] + points
            ch["dividends"] = sorted(set(ch["dividends"]) | {d for d in old["dividends"] if d[0] < first})
            ch["splits"] = sorted(set(ch.get("splits") or []) | {x for x in (old.get("splits") or []) if x[0] < first})
        except FetchError:
            pass
    n = 0
    with db.tx() as c:
        for ts, close in points:
            c.execute("INSERT OR REPLACE INTO prices(ticker,date,close,currency,source) VALUES(?,?,?,?,?)",
                      (ticker, ts[:10], close, ch["currency"], "Yahoo Finance"))
            n += 1
        for d, amt in ch["dividends"]:
            c.execute("INSERT OR REPLACE INTO dividends(ticker,date,amount,currency,source) VALUES(?,?,?,?,?)",
                      (ticker, d, amt, ch["currency"], "Yahoo Finance"))
        for d, ratio in ch.get("splits") or []:
            c.execute("INSERT OR REPLACE INTO splits(ticker,date,ratio,source) VALUES(?,?,?,?)", (ticker, d, ratio, "Yahoo Finance"))
    return n


def chart(ticker: str, period: str) -> dict:
    """Serie para el gráfico de la página del activo. Intradía en vivo; resto desde caché local si existe."""
    rng, itv = RANGES.get(period, RANGES["1y"])
    try:
        ch = yahoo_chart(symbol_for(ticker), rng, itv)
        return {"points": ch["points"], "currency": ch["currency"], "source": "Yahoo Finance", "live": True}
    except Exception as e:
        rows = db.q("SELECT date, close FROM prices WHERE ticker=? ORDER BY date", (ticker,))
        if not rows:
            return {"points": [], "error": str(e), "source": None, "live": False}
        from datetime import date, timedelta
        days = {"1d": 2, "1w": 7, "1m": 31, "6m": 183, "1y": 366, "5y": 1830}.get(period)
        if days:
            cut = (date.today() - timedelta(days=days)).isoformat()
            rows = [r for r in rows if r["date"] >= cut]
        return {"points": [(r["date"], r["close"]) for r in rows], "source": "caché local", "live": False,
                "error": str(e)}
