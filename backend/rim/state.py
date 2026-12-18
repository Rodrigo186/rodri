"""Estado de la cartera a partir de la base de datos local (fuente de verdad: operaciones registradas)."""
from __future__ import annotations

import time
from datetime import date

from . import db, finance
from .data import fx

_cache: dict = {}


def instruments() -> dict[str, dict]:
    return {r["ticker"]: r for r in db.q("SELECT * FROM instruments")}


def load_book(until: str | None = None) -> finance.Book:
    return finance.build_book(db.q("SELECT * FROM transactions ORDER BY date, id"),
                              db.q("SELECT * FROM cash_movements ORDER BY date, id"), until)


def current() -> dict:
    book = load_book()
    quotes = {r["ticker"]: r for r in db.q("SELECT * FROM quotes")}
    pos = finance.positions(book, quotes, fx.latest(), instruments())
    summ = finance.summary(book, pos)
    last_sync = db.get_setting("last_sync")
    q_ts = [p["quote_ts"] for p in pos if p["quote_ts"]]
    summ["last_sync"] = last_sync
    summ["oldest_quote"] = min(q_ts) if q_ts else None
    summ["fx"] = {k: v for k, v in fx.latest().items() if k != "EUR"}
    return {"summary": summ, "positions": pos, "realized": [r.__dict__ for r in book.realized]}


def history(step_days: int = 1) -> list[dict]:
    """Serie de patrimonio. Se cachea 5 min; se marca 'partial' cuando falta algún precio histórico."""
    key = ("hist", step_days, db.q1("SELECT COUNT(*) n, MAX(id) m FROM transactions")["m"],
           db.q1("SELECT COUNT(*) n FROM cash_movements")["n"], db.q1("SELECT COUNT(*) n FROM prices")["n"],
           db.q1("SELECT COUNT(*) n FROM fx_rates")["n"])
    hit = _cache.get("hist")
    if hit and hit[0] == key and time.time() - hit[1] < 300:
        return hit[2]
    txs = db.q("SELECT * FROM transactions ORDER BY date, id")
    cms = db.q("SELECT * FROM cash_movements ORDER BY date, id")
    tickers = sorted({t["ticker"] for t in txs})
    ps = {tk: finance.Series([(r["date"], r["close"]) for r in db.q("SELECT date, close FROM prices WHERE ticker=?", (tk,))])
          for tk in tickers}
    inst = instruments()
    ccy_of = {}
    for tk in tickers:
        r = db.q1("SELECT currency FROM prices WHERE ticker=? AND currency IS NOT NULL LIMIT 1", (tk,))
        ccy_of[tk] = (r and r["currency"]) or (inst.get(tk) or {}).get("currency") or "EUR"
    ccys = {finance.norm_ccy(c, 0)[0] for c in ccy_of.values()}
    fxs = {c: finance.Series([(r["date"], r["per_eur"]) for r in db.q("SELECT date, per_eur FROM fx_rates WHERE currency=?", (c,))])
           for c in ccys if c != "EUR"}
    h = finance.reconstruct_history(txs, cms, ps, fxs, ccy_of, date.today().isoformat(), step_days)
    # el último punto usa la cotización actual si existe
    if h:
        cur = current()["summary"]
        if cur["complete"]:
            h[-1].update({"market_value_eur": cur["market_value_eur"], "total_eur": cur["total_eur"],
                          "cash_eur": cur["cash_eur"], "partial": False})
    _cache["hist"] = (key, time.time(), h)
    return h


def returns() -> dict:
    h = history()
    flows = finance.external_flows(db.q("SELECT * FROM cash_movements"))
    res = finance.period_returns(h, flows, date.today().isoformat())
    # TIR (ponderada por dinero)
    cfs = [(d, -v) for d, v in flows.items()]
    if h:
        cfs.append((h[-1]["date"], h[-1]["total_eur"]))
    res["xirr"] = finance.xirr(cfs)
    res["partial_history"] = any(x["partial"] for x in h)
    return res


def invalidate() -> None:
    _cache.clear()
