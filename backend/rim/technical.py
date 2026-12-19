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
RISK_NOTE = ("Métricas calculadas con rentabilidades diarias en euros (tipos del BCE) y dividendos reinvertidos. Beta y "
             "correlaciones con rentabilidades semanales. Son datos del pasado: no garantizan el comportamiento futuro.")
RISK_FREE_FALLBACK = 0.02
RISK_YEARS = 3.0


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


def atr_close(v: list[float], n: int = 14) -> float | None:
    """Rango medio aproximado: media de la variación absoluta entre cierres de las últimas n sesiones.

    Solo se guardan cierres (no máximos ni mínimos), así que infravalora algo el ATR clásico.
    """
    if len(v) <= n:
        return None
    return sum(abs(v[i] - v[i - 1]) for i in range(len(v) - n, len(v))) / n


def forward_stats(v: list[float], h: int, lookback: int = 2520) -> dict | None:
    """Distribución histórica de rentabilidades a h sesiones (ventanas solapadas de los últimos ~10 años)."""
    v = v[-(lookback + h):]
    rets = sorted(v[i + h] / v[i] - 1 for i in range(len(v) - h) if v[i] > 0)
    if len(rets) < 120:
        return None
    q = lambda p: rets[min(len(rets) - 1, max(0, int(p * (len(rets) - 1))))]
    worst = rets[: max(1, len(rets) // 10)]
    p10, p50, p90 = q(0.10), q(0.50), q(0.90)
    es10 = sum(worst) / len(worst)
    return {"sessions": h, "samples": len(rets), "p10": p10, "p50": p50, "p90": p90,
            # las ventanas se solapan: la evidencia real equivale a muchas menos observaciones independientes
            "independent_windows": max(1, (len(v) - 1) // h),
            "prob_loss": sum(1 for r in rets if r < 0) / len(rets),
            "expected_shortfall_10": es10,
            # rentabilidad por unidad de riesgo: resultado mediano frente a la pérdida media del peor 10 % de los periodos
            "return_per_risk": (p50 / abs(es10)) if es10 < -1e-9 else None,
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
    ind["atr14"] = atr_close(v)
    return {"available": True, "ticker": ticker, "indicators": ind, "signals": signals, "horizons": horizons,
            "series": series, "sessions": len(v), "since": d[0],
            "note": ("DATOS FICTICIOS de demostración. " if config.DEMO else "") + TECH_NOTE,
            "source": "Datos ficticios (demo)" if config.DEMO else "Yahoo Finance (cierres guardados)"}


# ---------------------------------------------------------------- rentabilidad ajustada al riesgo

def _es(x: float, d: int = 1, sign: bool = False) -> str:
    """Número con coma decimal (formato español)."""
    return f"{x:{'+' if sign else ''}.{d}f}".replace(".", ",")


def risk_free_rate() -> dict:
    """Tipo sin riesgo anual: el que fije el titular, la facilidad de depósito del BCE guardada o un 2 % por defecto."""
    s = db.get_setting("risk_free_rate", None)
    if isinstance(s, (int, float)) and not isinstance(s, bool) and -0.05 <= s <= 0.20:
        return {"rate": float(s), "source": "fijado en Ajustes"}
    r = db.q1("SELECT value, date FROM macro WHERE series='ECB_DFR' ORDER BY date DESC LIMIT 1")
    if r and r["value"] is not None and -5 <= r["value"] <= 20:
        return {"rate": r["value"] / 100.0, "source": f"facilidad de depósito del BCE ({r['date']})"}
    return {"rate": RISK_FREE_FALLBACK, "source": "hipótesis por defecto (2 %)"}


def eur_total_return(ticker: str, years: float = RISK_YEARS, dividends: bool = True) -> dict | None:
    """Serie diaria en EUR de un activo: precios, dividendos por acción e índice de rentabilidad total.

    Los cierres de Yahoo están ajustados por splits pero no por dividendos; aquí el dividendo se reinvierte
    el día en que el valor cotiza ya sin él (rentabilidad del día = (cierre + dividendo) / cierre anterior).
    """
    pts = daily_closes(ticker, years)
    if len(pts) < 2:
        return None
    inst = db.q1("SELECT currency FROM instruments WHERE ticker=?", (ticker,))
    ccy, unit = finance.norm_ccy((inst and inst["currency"]) or "EUR", 1.0)
    fs, fx_ok = None, True
    if ccy != "EUR":
        since = (date.fromisoformat(pts[0][0]) - timedelta(days=10)).isoformat()
        fr = db.q("SELECT date, per_eur FROM fx_rates WHERE currency=? AND date>=? ORDER BY date", (ccy, since))
        if fr:
            fs = finance.Series([(r["date"], r["per_eur"]) for r in fr])
        else:
            fx_ok = False   # sin tipos de cambio: la serie queda en divisa local y se avisa
    divs: dict[str, float] = {}
    if dividends:
        for r in db.q("SELECT date, amount FROM dividends WHERE ticker=? AND date>? ORDER BY date", (ticker, pts[0][0])):
            if r["amount"] and r["amount"] > 0:
                divs[r["date"]] = divs.get(r["date"], 0.0) + float(r["amount"])
    ddates, k = sorted(divs), 0
    prices: list[tuple[str, float]] = []
    dps: dict[str, float] = {}
    for d, c in pts:
        rate = fs.at(d) if fs else 1.0
        if not rate:
            continue
        px = c * unit / rate
        dv = 0.0
        while k < len(ddates) and ddates[k] <= d:
            dv += divs[ddates[k]] * unit / rate
            k += 1
        if prices and 0 < dv < 0.5 * px:   # un «dividendo» mayor que medio precio es un error de datos: se ignora
            dps[d] = dv
        prices.append((d, px))
    if len(prices) < 2:
        return None
    tr, idx, prev = [], prices[0][1], prices[0][1]
    for i, (d, px) in enumerate(prices):
        if i:
            idx *= (px + dps.get(d, 0.0)) / prev
        prev = px
        tr.append((d, idx))
    return {"prices": prices, "dividends": dps, "total_return": tr, "currency": ccy, "fx_ok": fx_ok,
            "n_dividends": len(dps)}


def _paired_returns(a: list[tuple[str, float]], b: list[tuple[str, float]], step: int = 5):
    """Rentabilidades de las dos series en fechas comunes, cada «step» sesiones (semanales por defecto).

    Con datos diarios, los mercados que cierran a horas distintas parecerían menos correlacionados de lo que están.
    """
    da, dbb = dict(a), dict(b)
    common = sorted(set(da) & set(dbb))
    common = common[::-1][::step][::-1]
    if len(common) < 27:
        return None
    ra = [da[common[i]] / da[common[i - 1]] - 1 for i in range(1, len(common))]
    rb = [dbb[common[i]] / dbb[common[i - 1]] - 1 for i in range(1, len(common))]
    return ra, rb


def beta_corr(asset: list[tuple[str, float]], ref: list[tuple[str, float]] | None) -> tuple[float | None, float | None]:
    if not ref:
        return None, None
    pr = _paired_returns(asset, ref)
    if not pr:
        return None, None
    ra, rb = pr
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    var = sum((x - mb) ** 2 for x in rb) / (len(rb) - 1)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (len(rb) - 1)
    return (cov / var if var > 1e-12 else None), finance.correlation(ra, rb)


def risk_metrics(points: list[tuple[str, float]], rf: float = 0.0, benchmark: list[tuple[str, float]] | None = None,
                 portfolio: list[tuple[str, float]] | None = None) -> dict:
    """Sharpe, Sortino, caída máxima, Calmar, beta y correlaciones de una serie de valores diarios.

    - Sharpe = exceso medio diario sobre el tipo sin riesgo × 252 / volatilidad anualizada.
    - Sortino = mismo exceso / desviación a la baja anualizada (solo cuentan los días por debajo del tipo sin riesgo).
    - Calmar = rentabilidad anual compuesta / caída máxima del periodo.
    """
    if len(points) < 120:
        return {"available": False, "reason": "Menos de 120 sesiones: no hay histórico suficiente para medir el riesgo."}
    vals = [p[1] for p in points]
    rets = finance.returns_from_prices(vals)
    yrs = (date.fromisoformat(points[-1][0]) - date.fromisoformat(points[0][0])).days / 365.25
    vol = finance.stdev(rets) * math.sqrt(252)
    rf_d = rf / 252.0
    excess = sum(rets) / len(rets) - rf_d
    downside = math.sqrt(sum(min(r - rf_d, 0.0) ** 2 for r in rets) / len(rets)) * math.sqrt(252)
    mdd = finance.max_drawdown(vals)
    cg = finance.cagr(vals[0], vals[-1], yrs)
    beta, corr_b = beta_corr(points, benchmark)
    _, corr_p = beta_corr(points, portfolio)
    return {"available": True, "years": yrs, "sessions": len(points), "since": points[0][0], "until": points[-1][0],
            "ann_return": cg, "volatility": vol, "downside_deviation": downside,
            "sharpe": (excess * 252 / vol) if vol > 1e-9 else None,
            "sortino": (excess * 252 / downside) if downside > 1e-9 else None,
            "max_drawdown": mdd, "calmar": (cg / abs(mdd)) if (cg is not None and mdd < -1e-9) else None,
            "beta": beta, "corr_benchmark": corr_b, "corr_portfolio": corr_p, "risk_free": rf}


def benchmark_ticker() -> str | None:
    """Índice de referencia: el elegido en Ajustes o el primer ETF mundial del universo con histórico suficiente."""
    chosen = db.get_setting("benchmark_ticker", None)
    cands = ([str(chosen).upper()] if chosen else []) + (["DEMO-MUNDO"] if config.DEMO else []) + ["VWCE", "EUNL", "IWDA", "VT", "SPY"]
    since = (date.today() - timedelta(days=400)).isoformat()
    for t in cands:
        r = db.q1("SELECT COUNT(*) n FROM prices WHERE ticker=? AND date>=?", (t, since))
        if r and r["n"] >= 120:
            return t
    return None


def portfolio_series(years: float = RISK_YEARS) -> list[tuple[str, float]] | None:
    """Índice de la cartera actual (pesos de hoy, en EUR con dividendos) para medir correlaciones."""
    from . import state
    held = [(p["ticker"], p["market_value_eur"]) for p in state.current()["positions"] if p.get("market_value_eur")]
    series = {}
    for tk, _ in held:
        s = eur_total_return(tk, years)
        if s and len(s["total_return"]) >= 60:
            series[tk] = dict(s["total_return"])
    if not series:
        return None
    common = sorted(set.intersection(*(set(v) for v in series.values())))
    tot = sum(mv for tk, mv in held if tk in series)
    if len(common) < 60 or not tot:
        return None
    w = {tk: mv / tot for tk, mv in held if tk in series}
    idx, out = 100.0, [(common[0], 100.0)]
    for i in range(1, len(common)):
        idx *= 1 + sum(w[tk] * (series[tk][common[i]] / series[tk][common[i - 1]] - 1) for tk in w)
        out.append((common[i], idx))
    return out


def risk_context(years: float = RISK_YEARS) -> dict:
    """Datos comunes para medir varios activos de una vez: tipo sin riesgo, índice de referencia y cartera."""
    bt = benchmark_ticker()
    bs = eur_total_return(bt, years) if bt else None
    try:
        port = portfolio_series(years)
    except Exception:
        port = None
    return {"rf": risk_free_rate(), "benchmark": bt, "benchmark_points": bs["total_return"] if bs else None,
            "portfolio_points": port, "years": years}


def asset_risk(ticker: str, ctx: dict | None = None) -> dict:
    """Métricas de rentabilidad ajustada al riesgo de un activo (últimos 3 años, en EUR, con dividendos)."""
    ctx = ctx or risk_context()
    s = eur_total_return(ticker, ctx["years"])
    if not s:
        return {"available": False, "reason": "Sin cierres diarios guardados: sincroniza los históricos del activo."}
    m = risk_metrics(s["total_return"], ctx["rf"]["rate"], ctx["benchmark_points"], ctx["portfolio_points"])
    if not m.get("available"):
        return m
    notes = []
    if not s["fx_ok"]:
        notes.append(f"Sin tipos de cambio {s['currency']}/EUR guardados: métricas en divisa local.")
    if not ctx["benchmark"]:
        notes.append("Sin índice de referencia con histórico: añade y sincroniza un ETF mundial (p. ej. VWCE) para calcular la beta.")
    if m["years"] < 2:
        notes.append(f"Histórico corto ({_es(m['years'])} años): las métricas son poco fiables.")
    return {**m, "ticker": ticker, "benchmark": ctx["benchmark"], "risk_free_source": ctx["rf"]["source"],
            "dividends_included": s["n_dividends"], "in_eur": s["fx_ok"], "notes": notes,
            "note": ("DATOS FICTICIOS de demostración. " if config.DEMO else "") + RISK_NOTE}


def _gt(x, thr):
    return None if x is None else x > thr


def _lt(x, thr):
    return None if x is None else x < thr


def _ge(x, thr):
    return None if x is None else x >= thr


def horizon_scores(t: dict | None, quality: dict | None, valuation: dict | None, risk: dict | None = None,
                   inst: dict | None = None) -> dict:
    """Puntuaciones 0-10 por horizonte. Son filtros de cribado para priorizar la investigación, no recomendaciones.

    Cada criterio vale unos puntos. Un criterio cuyo dato no existe para ese activo (p. ej. fundamentales SEC en un
    ETF o en una acción europea) NO cuenta ni a favor ni en contra: se excluye del máximo y se lista en «na».
    """
    out = {}
    ind = (t or {}).get("indicators") if t and t.get("available") else None
    rk = risk if risk and risk.get("available") else None
    hz = (t or {}).get("horizons") or {}

    def sc(items, h):
        app = [(ok, p, txt) for ok, p, txt in items if ok is not None]
        mx = sum(p for _, p, _ in app)
        pts = sum(p for ok, p, _ in app if ok)
        return {"score": round(10 * pts / mx, 1) if mx else None, "criteria": [txt for ok, _, txt in app if ok],
                "missing": [txt for ok, _, txt in app if not ok], "na": [txt for ok, _, txt in items if ok is None],
                "max_points": mx, "return_per_risk": (hz.get(h) or {}).get("return_per_risk")}

    q = quality["score"] if quality else None
    if ind:
        out["corto"] = sc([
            (_gt(ind["ret_1m"], 0), 2, "Rentabilidad 1 mes positiva"),
            (_gt(ind["ret_3m"], 0), 2, "Rentabilidad 3 meses positiva"),
            ((ind["price"] > ind["sma50"]) if ind["sma50"] else None, 2, "Precio sobre la media de 50"),
            ((40 <= ind["rsi14"] <= 70) if ind["rsi14"] is not None else None, 2, "RSI entre 40 y 70 (sin sobrecompra)"),
            (_lt(ind["vol_20d"], 0.35), 1, "Volatilidad 20 sesiones < 35 %"),
            (_lt((hz.get("corto") or {}).get("prob_loss"), 0.45), 1, "Históricamente < 45 % de meses en pérdidas"),
            (_ge((hz.get("corto") or {}).get("return_per_risk"), 0.15), 1, "Mediana a 1 mes ≥ 15 % de la pérdida media del peor 10 %"),
            (_ge(rk and rk["sortino"], 1.0), 1, "Sortino (3 años) ≥ 1"),
        ], "corto")
        out["medio"] = sc([
            (_gt(ind["mom_12_1"], 0), 3, "Impulso 12-1 meses positivo"),
            (_gt(ind["ret_6m"], 0), 2, "Rentabilidad 6 meses positiva"),
            ((ind["price"] > ind["sma200"]) if ind["sma200"] else None, 2, "Precio sobre la media de 200"),
            (ind["max_drawdown_1y"] > -0.25, 1, "Caída máxima 1 año menor del 25 %"),
            (_ge(q, 5), 2, "Calidad fundamental ≥ 5/10"),
            (_ge(rk and rk["sharpe"], 0.5), 2, "Sharpe (3 años) ≥ 0,5"),
            (_ge((hz.get("medio") or {}).get("return_per_risk"), 0.35), 1, "Mediana a 6 meses ≥ 35 % de la pérdida media del peor 10 %"),
        ], "medio")
    pe = (valuation or {}).get("pe")
    fy = (valuation or {}).get("fcf_yield")
    rl = rk if rk and rk["years"] >= 2 else None   # el largo plazo exige al menos 2 años de histórico
    is_fund = bool(inst) and inst.get("type") in ("etf", "fund")
    ter = inst.get("ter") if inst else None
    largo = sc([
        (_ge(q, 7), 4, "Calidad fundamental ≥ 7/10"),
        (_ge(q, 5), 2, "Calidad fundamental ≥ 5/10"),
        ((pe is not None and pe < 30) if quality else None, 2, "PER < 30"),
        ((fy is not None and fy > 0.03) if quality else None, 2, "Rentabilidad FCF > 3 %"),
        (_gt(rl and rl["ann_return"], rl["risk_free"] if rl else 0), 2, "Rentabilidad anual (3 años, EUR, con dividendos) superior al tipo sin riesgo"),
        (_ge(rl and rl["sharpe"], 0.5), 2, "Sharpe (3 años) ≥ 0,5"),
        (_ge(rl and rl["calmar"], 0.5), 1, "Calmar ≥ 0,5 (rentabilidad anual frente a caída máxima)"),
        (_gt(rl and rl["max_drawdown"], -0.35), 1, "Caída máxima (3 años) menor del 35 %"),
        (_lt((hz.get("largo") or {}).get("prob_loss") if rl else None, 0.30), 2, "Históricamente < 30 % de años en pérdidas"),
        ((ter <= 0.003) if (is_fund and ter is not None) else None, 1, "Coste anual (TER) ≤ 0,30 %"),
    ], "largo")
    if largo["max_points"] >= 6:
        out["largo"] = largo
    return out


def rank_key(h: dict | None) -> tuple:
    """Orden del cribado: primero la puntuación y, a igualdad, la rentabilidad por unidad de riesgo del horizonte."""
    h = h or {}
    return (h.get("score") if h.get("score") is not None else -1.0,
            h.get("return_per_risk") if h.get("return_per_risk") is not None else -9.0)


# ---------------------------------------------------------------- simulación histórica (backtest)

def simulate_portfolio(prices: dict[str, finance.Series], dividends: dict[str, dict[str, float]], weights: dict[str, float],
                       days: list[str], initial: float = 10000.0, rebalance: str = "anual", fees: dict | None = None,
                       fx_assets: set[str] | None = None, taxes: bool = False) -> dict:
    """Motor de la simulación: compra inicial, dividendos reinvertidos, rebalanceo anual, comisiones e IRPF.

    - Comisión por operación = fija + % del importe (+ % de cambio de divisa en activos que no cotizan en EUR)
      + deslizamiento (diferencia entre el precio visto y el de ejecución).
    - Impuestos (si se activan): cada cambio de año se paga el IRPF del ahorro por las plusvalías realizadas al
      rebalancear y por los dividendos del año anterior (pérdidas compensadas según la regla del 25 %);
      «liquidation_tax» es lo que se pagaría además si se vendiera todo el último día. Coste medio por activo.
    - Hipótesis: operaciones al cierre del día, dividendos brutos reinvertidos sin comisión en el mismo activo.
    """
    from . import risk
    fees = fees or {}
    fixed, pctf = float(fees.get("fixed_eur") or 0), float(fees.get("pct") or 0)
    fxp, slip = float(fees.get("fx_pct") or 0), float(fees.get("slippage_pct") or 0)
    fx_assets = fx_assets or set()

    def cost_of(tk: str, amount: float) -> float:
        if amount < 0.01:
            return 0.0
        return fixed + amount * (pctf + slip + (fxp if tk in fx_assets else 0.0))

    units = {tk: 0.0 for tk in weights}
    basis = {tk: 0.0 for tk in weights}
    st = {"cash": float(initial), "fees": 0.0, "taxes": 0.0, "turnover": 0.0, "trades": 0, "gain_y": 0.0, "div_y": 0.0,
          "carry": 0.0, "divs": 0.0}

    def px(tk, d):
        return prices[tk].at(d)

    def rebalance_to(d):
        vals = {tk: units[tk] * px(tk, d) for tk in weights}
        total = sum(vals.values()) + st["cash"]
        est = 0.0
        for _ in range(3):   # el coste depende de lo que se mueve: un par de pasadas bastan
            net = max(total - est, 0.0)
            est = sum(cost_of(tk, abs(net * w - vals[tk])) for tk, w in weights.items())
        net = max(total - est, 0.0)
        for tk, w in weights.items():
            delta = net * w - vals[tk]
            if abs(delta) < 0.01:
                continue
            p = px(tk, d)
            if delta < 0 and units[tk] > 0:
                frac = min(1.0, -delta / vals[tk]) if vals[tk] > 0 else 0.0
                st["gain_y"] += -delta - basis[tk] * frac
                basis[tk] -= basis[tk] * frac
            else:
                basis[tk] += delta
            units[tk] += delta / p
            st["turnover"] += abs(delta)
            st["trades"] += 1
        st["fees"] += est
        st["cash"] = total - est - sum(units[tk] * px(tk, d) for tk in weights)

    def settle_year():
        if not taxes:
            return 0.0
        sb = risk.savings_base(st["gain_y"] - st["carry"], st["div_y"])
        st["carry"] = sb["pending_losses_eur"]
        st["gain_y"] = st["div_y"] = 0.0
        return risk.spanish_savings_tax(sb["base_eur"])

    def pay(d, amount):
        if amount <= 0:
            return
        total = sum(units[tk] * px(tk, d) for tk in weights) + st["cash"]
        amount = min(amount, total)
        from_cash = min(max(st["cash"], 0.0), amount)
        st["cash"] -= from_cash
        rest = amount - from_cash
        inv = total - st["cash"] - from_cash
        if rest > 0 and inv > 0:
            f = rest / inv
            for tk in weights:   # venta proporcional para pagar el impuesto (su propia plusvalía se imputa al año en curso)
                st["gain_y"] += units[tk] * px(tk, d) * f - basis[tk] * f
                basis[tk] *= 1 - f
                units[tk] *= 1 - f
        st["taxes"] += amount

    curve, year = [], days[0][:4]
    for i, d in enumerate(days):
        if i == 0:
            rebalance_to(d)
        else:
            if d[:4] != year:
                pay(d, settle_year())
            for tk in weights:
                dv = dividends.get(tk, {}).get(d)
                if dv and units[tk] > 0:
                    amt = units[tk] * dv
                    st["div_y"] += amt
                    st["divs"] += amt
                    units[tk] += amt / px(tk, d)
                    basis[tk] += amt
            if d[:4] != year:
                if rebalance == "anual":
                    rebalance_to(d)
                year = d[:4]
        curve.append((d, sum(units[tk] * px(tk, d) for tk in weights) + st["cash"]))
    final = curve[-1][1]
    liquidation_tax = sell_costs = 0.0
    if taxes:
        last = days[-1]
        unreal = sum(units[tk] * px(tk, last) - basis[tk] for tk in weights)
        sb = risk.savings_base(st["gain_y"] + unreal - st["carry"], st["div_y"])
        liquidation_tax = risk.spanish_savings_tax(sb["base_eur"])
    if fees:
        sell_costs = sum(cost_of(tk, units[tk] * px(tk, days[-1])) for tk in weights)
    return {"curve": curve, "final": final, "fees_eur": st["fees"], "taxes_paid_eur": st["taxes"], "turnover_eur": st["turnover"],
            "trades": st["trades"], "dividends_eur": st["divs"], "liquidation_tax_eur": liquidation_tax,
            "liquidation_costs_eur": sell_costs, "final_after_liquidation": final - liquidation_tax - sell_costs}


def yearly_returns(curve: list[tuple[str, float]], initial: float | None = None) -> list[dict]:
    """Rentabilidad de cada año natural: último valor del año frente al último del año anterior (encadenan con el total)."""
    out, base, year, last = [], (initial if initial else curve[0][1]), curve[0][0][:4], curve[0][1]
    for d, v in curve:
        if d[:4] != year:
            out.append({"year": year, "return": last / base - 1})
            base, year = last, d[:4]
        last = v
    out.append({"year": year, "return": last / base - 1})
    return out


def _curve_stats(curve: list[tuple[str, float]], rf: float, initial: float | None = None) -> dict:
    vals = [c[1] for c in curve]
    start = initial if initial else vals[0]
    yrs = (date.fromisoformat(curve[-1][0]) - date.fromisoformat(curve[0][0])).days / 365.25
    rets = finance.returns_from_prices(vals)
    vol = finance.stdev(rets) * math.sqrt(252) if len(rets) > 1 else None
    cg = finance.cagr(start, vals[-1], yrs)
    rf_d = rf / 252.0
    ex = (sum(rets) / len(rets) - rf_d) if rets else None
    dd = math.sqrt(sum(min(r - rf_d, 0.0) ** 2 for r in rets) / len(rets)) * math.sqrt(252) if rets else None
    mdd = finance.max_drawdown([start] + vals)
    return {"total_return": vals[-1] / start - 1, "cagr": cg, "volatility": vol, "max_drawdown": mdd,
            "sharpe": (ex * 252 / vol) if (vol and vol > 1e-9) else None,
            "sortino": (ex * 252 / dd) if (dd and dd > 1e-9) else None,
            "calmar": (cg / abs(mdd)) if (cg is not None and mdd < -1e-9) else None, "years": yrs}


def backtest_warnings(b: dict) -> list[dict]:
    """Avisos de solidez de la simulación (sesgos y sobreajuste). Nivel «alta» = no te fíes del resultado tal cual."""
    w = []

    def add(level, text):
        w.append({"level": level, "text": text})

    add("media", "Sesgo de selección: has elegido estos activos sabiendo cómo se han comportado. Una cartera escogida "
                 "mirando el pasado casi siempre sale bien en el pasado; eso no dice nada de los próximos años.")
    add("baja", "Sesgo de supervivencia: solo puedes simular activos que existen hoy; los que quebraron o se "
                "excluyeron de bolsa no aparecen.")
    if b["years"] < 3:
        add("alta", f"Periodo corto ({_es(b['years'])} años): no cubre un ciclo completo de mercado. Lo mínimo razonable son 5-10 años.")
    elif b["years"] < 7:
        add("media", f"Periodo de {_es(b['years'])} años: puede no incluir una crisis larga. Repite la prueba con 10 años si hay datos.")
    worst = min(b["max_drawdown"], (b.get("benchmark") or {}).get("max_drawdown") or 0)
    if worst > -0.15:
        add("alta", "El periodo no contiene ninguna caída superior al 15 %: la simulación no ha visto un mercado bajista "
                    "y el riesgo real será mayor que el mostrado.")
    if b.get("sharpe") is not None and b["sharpe"] > 1.5:
        add("alta", f"Sharpe {_es(b['sharpe'], 2)}: demasiado bueno. Resultados así suelen deberse a un periodo excepcional o "
                    "a sobreajuste y rara vez se repiten.")
    if b.get("cagr") is not None and b["cagr"] > 0.25:
        add("alta", f"Rentabilidad anual del {b['cagr'] * 100:.0f} %: muy por encima de lo que ha dado la bolsa a largo plazo "
                    "(6-8 % anual). No la uses como previsión.")
    top = max(b["weights"].values())
    if len(b["weights"]) < 4 or top > 0.40:
        add("media", f"Cartera concentrada ({len(b['weights'])} activos, el mayor pesa {top * 100:.0f} %): el resultado depende "
                     "de muy pocos valores.")
    hv = b.get("halves")
    if hv and hv[0]["cagr"] is not None and hv[1]["cagr"] is not None:
        a, c = hv[0]["cagr"], hv[1]["cagr"]
        if (a > 0) != (c > 0) or abs(a - c) > 0.15:
            add("media", f"Resultado inestable: {_es(a * 100, 1, True)} % anual en la primera mitad del periodo y {_es(c * 100, 1, True)} % en la "
                         "segunda. La media esconde dos comportamientos muy distintos.")
    if b.get("cost_drag_cagr") is not None and b["cost_drag_cagr"] > 0.01:
        add("media", f"Comisiones e impuestos restan {_es(b['cost_drag_cagr'] * 100)} puntos de rentabilidad anual.")
    bm = b.get("benchmark")
    if bm and bm.get("cagr") is not None and b.get("cagr") is not None and b["cagr"] < bm["cagr"]:
        add("media", f"La cartera ha rendido menos que el índice de referencia ({bm['ticker']}): "
                     f"{_es(b['cagr'] * 100)} % frente a {_es(bm['cagr'] * 100)} % anual.")
    if not bm:
        add("baja", "Sin índice de referencia con histórico para comparar: no se puede saber si un ETF indexado lo habría hecho mejor.")
    return w


def _load_eur(tk: str, years: float, start: str, use_div: bool):
    s = eur_total_return(tk, years + 0.1, dividends=use_div)
    if not s or not s["fx_ok"]:
        return None
    pts = [p for p in s["prices"] if p[0] >= start]
    if len(pts) < 40:
        return None
    return {"series": finance.Series(pts), "dividends": {d: v for d, v in s["dividends"].items() if d >= pts[0][0]},
            "fx": s["currency"] != "EUR"}


def backtest(weights: dict[str, float], years: int = 5, rebalance: str = "anual", initial: float = 10000.0,
             dividends: bool = True, costs: bool = True, taxes: bool = True, fees: dict | None = None,
             benchmark: str | None = "auto") -> dict:
    """Simulación histórica de una cartera en EUR (tipos BCE), con dividendos, comisiones, IRPF e índice de referencia.

    Es una SIMULACIÓN: usa precios pasados y supuestos simplificados; no predice resultados futuros.
    """
    from . import orders
    from .data import fx
    tot = sum(v for v in weights.values() if v > 0)
    if not tot:
        raise ValueError("Pesos vacíos")
    w = {k.upper(): v / tot for k, v in weights.items() if v > 0}
    start = (date.today() - timedelta(days=int(365.25 * years))).isoformat()
    bench = benchmark_ticker() if benchmark == "auto" else (benchmark.upper() if benchmark else None)
    if not config.OFFLINE:   # completa los tipos de cambio que falten (BCE, gratuito)
        for tk in list(w) + ([bench] if bench else []):
            inst = db.q1("SELECT currency FROM instruments WHERE ticker=?", (tk,))
            ccy = finance.norm_ccy((inst and inst["currency"]) or "EUR", 1.0)[0]
            first_fx = db.q1("SELECT MIN(date) d FROM fx_rates WHERE currency=?", (ccy,)) if ccy != "EUR" else None
            if first_fx is not None and (not first_fx["d"] or first_fx["d"] > start):
                try:
                    fx.refresh([ccy], start=(date.fromisoformat(start) - timedelta(days=10)).isoformat(), from_start=True)
                except Exception:
                    pass
    data, missing = {}, []
    for tk in w:
        d = _load_eur(tk, years, start, dividends)
        if d:
            data[tk] = d
        else:
            missing.append(tk)
    if missing:
        return {"available": False, "reason": f"Sin históricos suficientes (o sin tipo de cambio) para: {', '.join(missing)}. Sincroniza o revisa los tickers."}
    first = max(d["series"].dates[0] for d in data.values())
    days = sorted({x for d in data.values() for x in d["series"].dates if x >= first})
    fee_model = None
    if costs:
        fm = {**orders.fee_model(), **(fees or {})}
        fee_model = {"fixed_eur": max(float(fm.get("fixed_eur") or 0), 0), "pct": max(float(fm.get("pct") or 0), 0),
                     "fx_pct": max(float(fm.get("fx_pct") or 0), 0),
                     "slippage_pct": max(float(fm.get("slippage_pct") if fm.get("slippage_pct") is not None else 0.0005), 0)}
    rf = risk_free_rate()

    def run(ws, dat, fee, tax):
        return simulate_portfolio({t: dat[t]["series"] for t in ws}, {t: dat[t]["dividends"] for t in ws}, ws, days, initial,
                                  rebalance, fee, {t for t in ws if dat[t]["fx"]}, tax)

    sim = run(w, data, fee_model, taxes)
    curve = sim["curve"]
    stats = _curve_stats(curve, rf["rate"], initial)
    gross = run(w, data, None, False) if (costs or taxes) else sim
    gstats = _curve_stats(gross["curve"], rf["rate"], initial)
    mid = len(curve) // 2
    halves = [{"from": c[0][0], "to": c[-1][0], "cagr": _curve_stats(c, rf["rate"])["cagr"]}
              for c in (curve[:mid + 1], curve[mid:]) if len(c) > 20]
    bm = None
    if bench and w != {bench: 1.0}:
        bd = _load_eur(bench, years, start, dividends)
        if bd and bd["series"].dates[0] <= days[0]:
            bsim = simulate_portfolio({bench: bd["series"]}, {bench: bd["dividends"]}, {bench: 1.0}, days, initial, "no",
                                      fee_model, {bench} if bd["fx"] else set(), taxes)
            name = db.q1("SELECT name FROM instruments WHERE ticker=?", (bench,))
            bm = {"ticker": bench, "name": name and name["name"], **_curve_stats(bsim["curve"], rf["rate"], initial),
                  "final": bsim["final"], "final_after_liquidation": bsim["final_after_liquidation"],
                  "curve": bsim["curve"][:: max(1, len(bsim["curve"]) // 400)] + ([bsim["curve"][-1]] if len(bsim["curve"]) > 400 else [])}
    short = (date.fromisoformat(days[0]) - date.fromisoformat(start)).days > 30
    out = {"available": True, "weights": w, "start": days[0], "end": days[-1], "initial": initial, "final": sim["final"],
           **stats, "sharpe_like": stats["sharpe"],
           "yearly": yearly_returns(curve, initial),
           "curve": curve[:: max(1, len(curve) // 400)] + ([curve[-1]] if len(curve) > 400 else []),
           "rebalance": rebalance,
           "options": {"dividends": dividends, "costs": costs, "taxes": taxes, "fees": fee_model},
           "costs": {"fees_eur": sim["fees_eur"], "taxes_paid_eur": sim["taxes_paid_eur"], "turnover_eur": sim["turnover_eur"],
                     "trades": sim["trades"], "dividends_eur": sim["dividends_eur"],
                     "liquidation_tax_eur": sim["liquidation_tax_eur"], "liquidation_costs_eur": sim["liquidation_costs_eur"]},
           "final_after_liquidation": sim["final_after_liquidation"],
           "gross": {"final": gross["final"], "cagr": gstats["cagr"]},
           "cost_drag_cagr": (gstats["cagr"] - stats["cagr"]) if (gstats["cagr"] is not None and stats["cagr"] is not None) else None,
           "halves": halves, "benchmark": bm,
           "excess_cagr": (stats["cagr"] - bm["cagr"]) if (bm and bm["cagr"] is not None and stats["cagr"] is not None) else None,
           "risk_free": rf,
           "period_note": (f"Periodo más corto que el pedido: el histórico común de todos los activos empieza el {days[0]}." if short else None)}
    out["warnings"] = backtest_warnings(out)
    out["assumptions"] = [
        "Precios de cierre en EUR (tipos del BCE)" + (", dividendos brutos reinvertidos en el mismo activo." if dividends else ", sin dividendos."),
        ("Comisiones del modelo de Ajustes (fija + porcentaje + cambio de divisa) y deslizamiento del "
         f"{_es(fee_model['slippage_pct'] * 100, 2)} % por operación." if fee_model else "Sin comisiones ni deslizamiento."),
        ("IRPF del ahorro (tramos 19-30 %) sobre plusvalías realizadas y dividendos, pagado al cambiar de año; "
         "«valor tras liquidar» descuenta además el impuesto de vender todo el último día." if taxes else "Sin impuestos."),
        "Rebalanceo " + ("anual, en la primera sesión de cada año." if rebalance == "anual" else "desactivado (comprar y mantener)."),
        "El TER de los ETF ya está descontado en su precio. No incluye inflación ni retenciones en origen de dividendos extranjeros.",
    ]
    out["note"] = ("DATOS FICTICIOS de demostración. " if config.DEMO else "") + (
        "Resultado SIMULADO con precios históricos: rentabilidades pasadas no garantizan rentabilidades futuras.")
    return out
