"""Análisis técnico y relación riesgo/rentabilidad a partir de cierres diarios (datos locales).

Todo se calcula con los precios guardados en la base de datos (Yahoo Finance, cierres ajustados por splits,
sin dividendos). Las señales técnicas describen el comportamiento pasado del precio; su capacidad de predicción
es limitada y no son recomendaciones de compra o venta.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from . import config, db, finance

HORIZONS = {"corto": (21, "1 mes"), "medio": (126, "6 meses"), "largo": (252, "1 año")}
TECH_NOTE = ("Indicadores calculados con cierres diarios de Yahoo Finance (sin dividendos). Describen el pasado; "
             "no predicen el futuro ni son una recomendación.")


def daily_closes(ticker: str, years: float = 10) -> list[tuple[str, float]]:
    """Cierres diarios recientes (descarta los puntos mensuales antiguos)."""
    since = (date.today() - timedelta(days=int(365.25 * years))).isoformat()
    rows = db.q("SELECT date, close FROM prices WHERE ticker=? AND date>=? AND close>0 ORDER BY date", (ticker, since))
    pts = [(r["date"], float(r["close"])) for r in rows]
    # Solo el tramo final con datos realmente diarios (huecos < 7 días)
    start = 0
    for i in range(len(pts) - 1, 0, -1):
        if (date.fromisoformat(pts[i][0]) - date.fromisoformat(pts[i - 1][0])).days > 7:
            start = i
            break
    return pts[start:]


def sma(v: list[float], n: int) -> list[float | None]:
    out, s = [], 0.0
    for i, x in enumerate(v):
        s += x
        if i >= n:
            s -= v[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def ema(v: list[float], n: int) -> list[float | None]:
    out, k, e = [], 2 / (n + 1), None
    for i, x in enumerate(v):
        if i < n - 1:
            out.append(None)
            continue
        e = sum(v[:n]) / n if e is None else x * k + e * (1 - k)
        out.append(e)
    return out


def rsi(v: list[float], n: int = 14) -> list[float | None]:
    """RSI de Wilder."""
    out: list[float | None] = [None] * len(v)
    if len(v) <= n:
        return out
    gains = [max(v[i] - v[i - 1], 0) for i in range(1, len(v))]
    losses = [max(v[i - 1] - v[i], 0) for i in range(1, len(v))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for i in range(n, len(v)):
        if i > n:
            ag = (ag * (n - 1) + gains[i - 1]) / n
            al = (al * (n - 1) + losses[i - 1]) / n
        if al == 0:
            out[i] = 50.0 if ag == 0 else 100.0   # serie plana: neutral, no «sobrecompra»
        else:
            out[i] = 100 - 100 / (1 + ag / al)
    return out


def _ret(v: list[float], days: int) -> float | None:
    return v[-1] / v[-1 - days] - 1 if len(v) > days and v[-1 - days] > 0 else None


def forward_stats(v: list[float], h: int, lookback: int = 2520) -> dict | None:
    """Distribución histórica de rentabilidades a h sesiones (ventanas solapadas de los últimos ~10 años)."""
    v = v[-(lookback + h):]
    rets = sorted(v[i + h] / v[i] - 1 for i in range(len(v) - h) if v[i] > 0)
    if len(rets) < 120:
        return None
    q = lambda p: rets[min(len(rets) - 1, max(0, int(p * (len(rets) - 1))))]
    worst = rets[: max(1, len(rets) // 10)]
    p10, p50, p90 = q(0.10), q(0.50), q(0.90)
    return {"sessions": h, "samples": len(rets), "p10": p10, "p50": p50, "p90": p90,
            "prob_loss": sum(1 for r in rets if r < 0) / len(rets),
            "expected_shortfall_10": sum(worst) / len(worst),
            "reward_risk": (p90 / abs(p10)) if p10 < 0 and p90 > 0 else None}


def analyze(ticker: str) -> dict:
    pts = daily_closes(ticker)
    if len(pts) < 60:
        return {"available": False, "reason": "Menos de 60 cierres diarios guardados: sincroniza los históricos del activo."}
    d = [p[0] for p in pts]
    v = [p[1] for p in pts]
    s20, s50, s200 = sma(v, 20), sma(v, 50), sma(v, 200)
    e12, e26 = ema(v, 12), ema(v, 26)
    macd = [(a - b) if a is not None and b is not None else None for a, b in zip(e12, e26)]
    sig_src = [x for x in macd if x is not None]
    sig = ema(sig_src, 9) if len(sig_src) >= 9 else []
    macd_sig = ([None] * (len(macd) - len(sig)) + sig) if sig else [None] * len(macd)
    r14 = rsi(v)
    rets = finance.returns_from_prices(v)
    last = v[-1]
    win = v[-252:]
    # Bandas de Bollinger: desviación típica poblacional de 20 sesiones (definición estándar)
    sd20 = (finance.stdev(v[-20:]) * math.sqrt(19 / 20)) if len(v) >= 20 else None
    ind = {
        "price": last, "date": d[-1],
        "sma20": s20[-1], "sma50": s50[-1], "sma200": s200[-1],
        "rsi14": r14[-1], "macd": macd[-1], "macd_signal": macd_sig[-1],
        "bb_upper": (s20[-1] + 2 * sd20) if s20[-1] and sd20 else None,
        "bb_lower": (s20[-1] - 2 * sd20) if s20[-1] and sd20 else None,
        "ret_1m": _ret(v, 21), "ret_3m": _ret(v, 63), "ret_6m": _ret(v, 126), "ret_12m": _ret(v, 252),
        "mom_12_1": (v[-22] / v[-253] - 1) if len(v) > 253 else None,
        "vol_20d": finance.stdev(rets[-20:]) * math.sqrt(252) if len(rets) >= 20 else None,
        "vol_1y": finance.stdev(rets[-252:]) * math.sqrt(252) if len(rets) >= 60 else None,
        "high_52w": max(win), "low_52w": min(win),
        "from_high_52w": last / max(win) - 1, "from_low_52w": last / min(win) - 1,
        "max_drawdown_1y": finance.max_drawdown(win),
        "support_60d": min(v[-60:]), "resistance_60d": max(v[-60:]),
    }
    signals = []
    def add(kind, txt):
        signals.append({"type": kind, "text": txt})
    if ind["sma200"]:
        add("pos" if last > ind["sma200"] else "neg",
            f"Precio {'por encima' if last > ind['sma200'] else 'por debajo'} de la media de 200 sesiones (tendencia de fondo {'alcista' if last > ind['sma200'] else 'bajista'}).")
    if ind["sma50"] and ind["sma200"]:
        add("pos" if ind["sma50"] > ind["sma200"] else "neg",
            f"Media de 50 {'por encima' if ind['sma50'] > ind['sma200'] else 'por debajo'} de la de 200 sesiones.")
    if ind["rsi14"] is not None:
        if ind["rsi14"] >= 70:
            add("neg", f"RSI {ind['rsi14']:.0f}: zona de sobrecompra (mayor riesgo de corrección a corto plazo).")
        elif ind["rsi14"] <= 30:
            add("pos", f"RSI {ind['rsi14']:.0f}: zona de sobreventa (posible rebote, también posible caída prolongada).")
        else:
            add("neu", f"RSI {ind['rsi14']:.0f}: zona neutral.")
    if ind["macd"] is not None and ind["macd_signal"] is not None:
        add("pos" if ind["macd"] > ind["macd_signal"] else "neg",
            f"MACD {'por encima' if ind['macd'] > ind['macd_signal'] else 'por debajo'} de su señal (impulso {'creciente' if ind['macd'] > ind['macd_signal'] else 'decreciente'}).")
    if ind["from_high_52w"] > -0.03:
        add("neu", "Cotiza cerca de máximos de 52 semanas.")
    elif ind["from_high_52w"] < -0.30:
        add("neg", f"Está un {abs(ind['from_high_52w']) * 100:.0f} % por debajo de su máximo de 52 semanas.")
    horizons = {k: {**(forward_stats(v, h) or {}), "label": lbl} for k, (h, lbl) in HORIZONS.items()}
    n = min(len(v), 260)
    series = {"dates": d[-n:], "close": v[-n:], "sma50": s50[-n:], "sma200": s200[-n:], "rsi14": r14[-n:]}
    return {"available": True, "ticker": ticker, "indicators": ind, "signals": signals, "horizons": horizons,
            "series": series, "sessions": len(v), "since": d[0],
            "note": ("DATOS FICTICIOS de demostración. " if config.DEMO else "") + TECH_NOTE,
            "source": "Datos ficticios (demo)" if config.DEMO else "Yahoo Finance (cierres guardados)"}


def horizon_scores(t: dict | None, quality: dict | None, valuation: dict | None) -> dict:
    """Puntuaciones 0-10 por horizonte. Son filtros de cribado para priorizar la investigación, no recomendaciones."""
    out = {}
    ind = (t or {}).get("indicators") if t and t.get("available") else None
    def sc(items):
        pts = sum(p for ok, p, _ in items if ok)
        mx = sum(p for _, p, _ in items)
        return {"score": round(10 * pts / mx, 1) if mx else None, "criteria": [txt for ok, _, txt in items if ok],
                "missing": [txt for ok, _, txt in items if not ok]}
    if ind:
        hz = t["horizons"]
        out["corto"] = sc([
            ((ind["ret_1m"] or 0) > 0, 2, "Rentabilidad 1 mes positiva"),
            ((ind["ret_3m"] or 0) > 0, 2, "Rentabilidad 3 meses positiva"),
            (bool(ind["sma50"]) and ind["price"] > ind["sma50"], 2, "Precio sobre la media de 50"),
            (ind["rsi14"] is not None and 40 <= ind["rsi14"] <= 70, 2, "RSI entre 40 y 70 (sin sobrecompra)"),
            ((ind["vol_20d"] or 1) < 0.35, 1, "Volatilidad 20 sesiones < 35 %"),
            ((hz["corto"].get("prob_loss") or 1) < 0.45, 1, "Históricamente < 45 % de meses en pérdidas"),
        ])
        out["medio"] = sc([
            ((ind["mom_12_1"] or 0) > 0, 3, "Impulso 12-1 meses positivo"),
            ((ind["ret_6m"] or 0) > 0, 2, "Rentabilidad 6 meses positiva"),
            (bool(ind["sma200"]) and ind["price"] > ind["sma200"], 2, "Precio sobre la media de 200"),
            (ind["max_drawdown_1y"] > -0.25, 1, "Caída máxima 1 año menor del 25 %"),
            (bool(quality) and quality["score"] >= 5, 2, "Calidad fundamental ≥ 5/10"),
        ])
    if quality:
        pe = (valuation or {}).get("pe")
        fy = (valuation or {}).get("fcf_yield")
        out["largo"] = sc([
            (quality["score"] >= 7, 4, "Calidad fundamental ≥ 7/10"),
            (quality["score"] >= 5, 2, "Calidad fundamental ≥ 5/10"),
            (pe is not None and pe < 30, 2, "PER < 30"),
            (fy is not None and fy > 0.03, 2, "Rentabilidad FCF > 3 %"),
        ])
    return out


def backtest(weights: dict[str, float], years: int = 5, rebalance: str = "anual", initial: float = 10000.0) -> dict:
    """Simulación histórica de una cartera (precios en divisa local convertidos a EUR con el BCE). Sin dividendos ni costes."""
    from .data import fx
    tot = sum(w for w in weights.values() if w > 0)
    if not tot:
        raise ValueError("Pesos vacíos")
    w = {k.upper(): v / tot for k, v in weights.items() if v > 0}
    start = (date.today() - timedelta(days=int(365.25 * years))).isoformat()
    series, missing = {}, []
    for tk in w:
        inst = db.q1("SELECT currency FROM instruments WHERE ticker=?", (tk,))
        pts = [p for p in daily_closes(tk, years + 0.1) if p[0] >= start]
        if len(pts) < 40:
            missing.append(tk)
            continue
        ccy, _ = finance.norm_ccy((inst and inst["currency"]) or "EUR", 1.0)
        div = 100.0 if (inst and inst["currency"] in ("GBp", "GBX")) else 1.0
        rate = {}
        if ccy != "EUR":
            first_fx = db.q1("SELECT MIN(date) d FROM fx_rates WHERE currency=?", (ccy,))
            if (not first_fx or not first_fx["d"] or first_fx["d"] > pts[0][0]) and not config.OFFLINE:
                try:  # completa el tramo de tipos de cambio que falte (BCE, gratuito)
                    fx.refresh([ccy], start=(date.fromisoformat(pts[0][0]) - timedelta(days=10)).isoformat(), from_start=True)
                except Exception:
                    pass
            fx_from = (date.fromisoformat(start) - timedelta(days=10)).isoformat()
            rate = {r["date"]: r["per_eur"] for r in db.q("SELECT date, per_eur FROM fx_rates WHERE currency=? AND date>=?", (ccy, fx_from))}
            if not rate:
                missing.append(tk)
                continue
        fs = finance.Series(list(rate.items())) if rate else None
        series[tk] = finance.Series([(d, c / div / (fs.at(d) if fs else 1.0)) for d, c in pts if (not fs or fs.at(d))])
    if missing:
        return {"available": False, "reason": f"Sin históricos suficientes (o sin tipo de cambio) para: {', '.join(missing)}. Sincroniza o revisa los tickers."}
    first = max(s.dates[0] for s in series.values())
    days = sorted({d for s in series.values() for d in s.dates if d >= first})
    units = {tk: initial * wt / series[tk].at(first) for tk, wt in w.items()}
    curve, last_reb = [], first[:4]
    for d in days:
        val = sum(units[tk] * series[tk].at(d) for tk in w)
        if rebalance == "anual" and d[:4] != last_reb:
            units = {tk: val * wt / series[tk].at(d) for tk, wt in w.items()}
            last_reb = d[:4]
        curve.append((d, val))
    vals = [c[1] for c in curve]
    short = (date.fromisoformat(days[0]) - date.fromisoformat(start)).days > 30
    rets = finance.returns_from_prices(vals)
    yrs = (date.fromisoformat(days[-1]) - date.fromisoformat(days[0])).days / 365.25
    vol = finance.stdev(rets) * math.sqrt(252) if rets else None
    cg = finance.cagr(vals[0], vals[-1], yrs)
    yearly: dict[str, list[float]] = {}
    for d, x in curve:
        yearly.setdefault(d[:4], []).append(x)
    return {"available": True, "weights": w, "start": days[0], "end": days[-1], "initial": initial, "final": vals[-1],
            "total_return": vals[-1] / vals[0] - 1, "cagr": cg, "volatility": vol, "max_drawdown": finance.max_drawdown(vals),
            "sharpe_like": (cg / vol) if cg is not None and vol else None,
            "yearly": [{"year": y, "return": xs[-1] / xs[0] - 1} for y, xs in yearly.items()],
            "curve": curve[:: max(1, len(curve) // 400)] + ([curve[-1]] if len(curve) > 400 else []),
            "rebalance": rebalance,
            "period_note": (f"Periodo más corto que el pedido: el histórico común de todos los activos empieza el {days[0]}." if short else None),
            "note": "Simulación con precios históricos en EUR (tipos BCE), sin dividendos, impuestos ni comisiones. "
                    "Resultado SIMULADO: rentabilidades pasadas no garantizan rentabilidades futuras."}
