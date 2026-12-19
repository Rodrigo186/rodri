"""Estado de la cartera a partir de la base de datos local (fuente de verdad: operaciones registradas)."""
from __future__ import annotations

import time
from datetime import date

from . import db, finance
from .data import fx

_cache: dict = {}


def instruments() -> dict[str, dict]:
    return {r["ticker"]: r for r in db.q("SELECT * FROM instruments")}


def transactions() -> tuple[list[dict], list[dict]]:
    """Operaciones registradas, expresadas en acciones posteriores a los splits conocidos (tabla splits)."""
    return finance.adjust_for_splits(db.q("SELECT * FROM transactions ORDER BY date, id"),
                                     db.q("SELECT ticker, date, ratio FROM splits"), date.today().isoformat())


def load_book(until: str | None = None) -> finance.Book:
    return finance.build_book(transactions()[0], db.q("SELECT * FROM cash_movements ORDER BY date, id"), until)


def current() -> dict:
    book = load_book()
    split_adj = transactions()[1]
    quotes = {r["ticker"]: r for r in db.q("SELECT * FROM quotes")}
    pos = finance.positions(book, quotes, fx.latest(), instruments())
    summ = finance.summary(book, pos)
    last_sync = db.get_setting("last_sync")
    q_ts = [p["quote_ts"] for p in pos if p["quote_ts"]]
    summ["last_sync"] = last_sync
    summ["oldest_quote"] = min(q_ts) if q_ts else None
    summ["fx"] = {k: v for k, v in fx.latest().items() if k != "EUR"}
    summ["split_adjustments"] = split_adj
    return {"summary": summ, "positions": pos, "realized": [r.__dict__ for r in book.realized]}


def history(step_days: int = 1) -> list[dict]:
    """Serie de patrimonio. Se cachea 5 min; se marca 'partial' cuando falta algún precio histórico."""
    key = ("hist", step_days, db.q1("SELECT COUNT(*) n, MAX(id) m FROM transactions")["m"],
           db.q1("SELECT COUNT(*) n FROM cash_movements")["n"], db.q1("SELECT COUNT(*) n FROM prices")["n"],
           db.q1("SELECT COUNT(*) n FROM fx_rates")["n"], db.q1("SELECT COUNT(*) n FROM splits")["n"])
    hit = _cache.get("hist")
    if hit and hit[0] == key and time.time() - hit[1] < 300:
        return hit[2]
    txs = transactions()[0]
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


def investments() -> list[dict]:
    """Cada inversión realizada (abierta o cerrada): cuánto se metió, cuánto vale, cuánto se ha ganado y su evolución."""
    st = current()
    pos = {p["ticker"]: p for p in st["positions"]}
    inst = instruments()
    txs = db.q("SELECT * FROM transactions ORDER BY date, id")
    divs = {r["ticker"]: r["s"] for r in db.q("SELECT UPPER(ticker) ticker, SUM(amount_eur) s FROM cash_movements "
                                                "WHERE type='dividend' AND ticker IS NOT NULL GROUP BY UPPER(ticker)")}
    out: dict[str, dict] = {}
    for t in txs:
        tk = t["ticker"].upper()
        _, price = finance.norm_ccy(t["currency"], float(t["price"]))
        gross = float(t["quantity"]) * price * float(t["fx_to_eur"] or 1)
        o = out.setdefault(tk, {"ticker": tk, "name": (inst.get(tk) or {}).get("name") or tk, "type": (inst.get(tk) or {}).get("type") or "stock",
                                "invested_eur": 0.0, "sold_eur": 0.0, "buys": 0, "sells": 0, "first_date": t["date"][:10]})
        if t["side"] == "buy":
            o["invested_eur"] += gross + float(t["fees_eur"] or 0); o["buys"] += 1
        else:
            o["sold_eur"] += gross - float(t["fees_eur"] or 0); o["sells"] += 1
        o["last_date"] = t["date"][:10]
    real: dict[str, float] = {}
    for r in st["realized"]:
        real[r["ticker"]] = real.get(r["ticker"], 0) + r["gain_eur"]
    for tk, o in out.items():
        p = pos.get(tk)
        o["open"] = p is not None
        o["quantity"] = p["quantity"] if p else 0
        o["cost_open_eur"] = p["cost_eur"] if p else 0
        o["value_eur"] = p["market_value_eur"] if p else 0
        o["unrealized_eur"] = p["pnl_eur"] if p else 0
        o["realized_eur"] = real.get(tk, 0.0)
        o["dividends_eur"] = divs.get(tk, 0.0)
        o["day_change_pct"] = p["day_change_pct"] if p else None
        o["weight"] = p["weight"] if p else None
        o["total_gain_eur"] = None if (p and p["pnl_eur"] is None) else (o["unrealized_eur"] or 0) + o["realized_eur"] + o["dividends_eur"]
        o["return_pct"] = (o["total_gain_eur"] / o["invested_eur"]) if (o["total_gain_eur"] is not None and o["invested_eur"]) else None
        rows = db.q("SELECT date, close FROM prices WHERE ticker=? AND date>=? ORDER BY date", (tk, o["first_date"]))
        step = max(1, len(rows) // 60)
        o["spark"] = [r["close"] for r in rows[::step]] + ([rows[-1]["close"]] if rows and (len(rows) - 1) % step else [])
    res = list(out.values())
    res.sort(key=lambda o: (not o["open"], -(o["value_eur"] or 0), -(o["invested_eur"])))
    return res
