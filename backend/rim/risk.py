"""Agente de riesgos: análisis cuantitativo de la cartera, límites y fiscalidad española aproximada."""
from __future__ import annotations

from .fmt import eur, num, pct

import math
from datetime import date, timedelta

from . import db, finance

DEFAULT_LIMITS = {
    "max_position_pct": 0.20,        # peso máximo por empresa individual
    "max_etf_position_pct": 0.60,    # peso máximo por fondo/ETF diversificado
    "max_sector_pct": 0.40,
    "max_country_pct": 0.70,
    "max_currency_non_eur_pct": 0.80,
    "max_order_eur": 5000.0,
    "max_daily_orders_eur": 10000.0,
    "min_cash_eur": 0.0,
    "allowed_types": ["stock", "etf", "fund"],
}

# Escenarios de crisis: caída hipotética por tipo/sector (inspirados en episodios históricos; aproximados).
STRESS = {
    "Crisis financiera 2008 (aprox.)": {"default": -0.50, "etf": -0.40, "fund": -0.35, "bond": -0.05, "Tecnología": -0.50, "Financiero": -0.70},
    "Pandemia 2020 (caída de feb-mar, aprox.)": {"default": -0.34, "etf": -0.33, "bond": 0.0, "Energía": -0.55, "Tecnología": -0.28},
    "Estallido burbuja tecnológica 2000-02 (aprox.)": {"default": -0.45, "etf": -0.45, "bond": 0.08, "Tecnología": -0.78, "Semiconductores": -0.80},
    "Subida brusca de tipos 2022 (aprox.)": {"default": -0.25, "etf": -0.18, "bond": -0.17, "Tecnología": -0.33},
    "Caída moderada del mercado (-15 %)": {"default": -0.15, "bond": 0.02},
}

# Tramos de la base del ahorro IRPF (estatales+autonómicos agregados, vigentes desde 2025).
SAVINGS_BRACKETS = [(6000, 0.19), (50000, 0.21), (200000, 0.23), (300000, 0.27), (math.inf, 0.30)]


def limits() -> dict:
    return {**DEFAULT_LIMITS, **db.get_setting("risk_limits", {})}


def spanish_savings_tax(base: float) -> float:
    if base <= 0:
        return 0.0
    tax, prev = 0.0, 0.0
    for top, rate in SAVINGS_BRACKETS:
        chunk = min(base, top) - prev
        if chunk <= 0:
            break
        tax += chunk * rate
        prev = top
    return tax


def tax_report(realized: list[dict], dividends_eur: float, year: int, transactions: list[dict]) -> dict:
    rows = [r for r in realized if r["date"][:4] == str(year)]
    gains = sum(r["gain_eur"] for r in rows if r["gain_eur"] > 0)
    losses = sum(r["gain_eur"] for r in rows if r["gain_eur"] < 0)
    # Regla de los dos meses (art. 33.5 LIRPF): pérdida no computable si se recompran valores homogéneos
    # en los dos meses anteriores o posteriores (cotizados).
    two_month = []
    for r in rows:
        if r["gain_eur"] >= 0:
            continue
        d = date.fromisoformat(r["date"])
        lo, hi = (d - timedelta(days=61)).isoformat(), (d + timedelta(days=61)).isoformat()
        rebuys = [t for t in transactions if t["ticker"] == r["ticker"] and t["side"] == "buy"
                  and lo <= t["date"][:10] <= hi and t["date"][:10] != r["date"] and t["date"][:10] not in r["buy_dates"]]
        if rebuys:
            two_month.append({"ticker": r["ticker"], "date": r["date"], "loss_eur": r["gain_eur"],
                              "rebuy_dates": [t["date"][:10] for t in rebuys]})
    net = gains + losses
    base = net + dividends_eur
    return {
        "year": year, "realized_gains_eur": gains, "realized_losses_eur": losses, "net_eur": net,
        "dividends_eur": dividends_eur, "estimated_tax_eur": spanish_savings_tax(max(base, 0)),
        "two_month_rule_warnings": two_month,
        "notes": [
            "Estimación orientativa de la base del ahorro (IRPF). No sustituye a un asesor fiscal ni a los datos fiscales de tu bróker.",
            "Coste calculado por FIFO e incluye comisiones de compra y venta.",
            "Las pérdidas netas pueden compensarse con rendimientos del capital mobiliario (límite 25 %) y arrastrarse 4 años.",
            "Dividendos extranjeros: posible doble imposición internacional deducible (límites según convenio).",
            "Los ETF no tienen régimen de traspaso sin tributar; los fondos de inversión españoles/registrados en la CNMV sí.",
        ],
    }


def analyze(state: dict) -> dict:
    pos = state["positions"]
    summ = state["summary"]
    lim = limits()
    total = summ["total_eur"] or 0
    mv = summ["market_value_eur"] or 0
    findings = []

    def add(level, kind, msg, ticker=None):
        findings.append({"level": level, "kind": kind, "message": msg, "ticker": ticker})

    for p in pos:
        w = (p["market_value_eur"] or 0) / total if total else 0
        cap = lim["max_etf_position_pct"] if p["type"] in ("etf", "fund") else lim["max_position_pct"]
        if w > cap:
            add("alta", "concentracion", f"{p['ticker']} pesa {pct(w, 1)} del patrimonio (límite {pct(cap, 0)}).", p["ticker"])
    by_sector = finance.group_weights(pos, "sector")
    for g in by_sector:
        if g["label"] != "Diversificado" and g["weight"] > lim["max_sector_pct"]:
            add("media", "sector", f"El sector {g['label']} supone el {pct(g['weight'], 1)} de lo invertido (límite {pct(lim['max_sector_pct'], 0)}).")
    by_country = finance.group_weights(pos, "country")
    for g in by_country:
        if g["label"] not in ("Global", "Diversificado") and g["weight"] > lim["max_country_pct"]:
            add("media", "pais", f"{g['label']} supone el {pct(g['weight'], 1)} de lo invertido.")
    by_ccy = finance.group_weights(pos, "currency")
    non_eur = sum(g["value_eur"] for g in by_ccy if g["label"] != "EUR")
    if mv and non_eur / mv > lim["max_currency_non_eur_pct"]:
        add("media", "divisa", f"El {pct(non_eur / mv, 1)} de lo invertido está en divisas distintas del euro (riesgo de tipo de cambio).")
    if summ["missing_prices"]:
        add("media", "datos", f"Sin cotización actual para: {', '.join(summ['missing_prices'])}. Los totales son incompletos.")
    if len([p for p in pos if p["type"] == "stock"]) and len(pos) < 5 and not any(p["type"] in ("etf", "fund") for p in pos):
        add("media", "diversificacion", "Menos de 5 posiciones y ningún fondo diversificado: riesgo específico elevado.")
    if total and summ["cash_eur"] / total > 0.30:
        add("baja", "liquidez", f"El efectivo supone el {pct(summ['cash_eur'] / total, 1)} del patrimonio (posible inflación/coste de oportunidad).")
    if summ["cash_eur"] < -0.005:
        add("alta", "efectivo", "El efectivo calculado es negativo: revisa aportaciones y operaciones registradas.")

    # Volatilidad, correlación y caída máxima a partir de precios históricos (1 año)
    cut = (date.today() - timedelta(days=400)).isoformat()
    rets = {}
    for p in pos:
        rows = db.q("SELECT date, close FROM prices WHERE ticker=? AND date>=? ORDER BY date", (p["ticker"], cut))
        if len(rows) > 30:
            rets[p["ticker"]] = {r["date"]: r["close"] for r in rows}
    vol = {}
    common = None
    for tk, ser in rets.items():
        common = set(ser) if common is None else common & set(ser)
    corr_matrix = []
    port_vol = None
    if rets and common and len(common) > 30:
        dates = sorted(common)
        series = {tk: finance.returns_from_prices([rets[tk][d] for d in dates]) for tk in rets}
        for tk, r in series.items():
            vol[tk] = finance.stdev(r) * math.sqrt(252)
        tks = list(series)
        for a in tks:
            corr_matrix.append([finance.correlation(series[a], series[b]) for b in tks])
        weights = {p["ticker"]: (p["market_value_eur"] or 0) / mv for p in pos if mv and p["ticker"] in series}
        n = len(series[tks[0]])
        port = [sum(weights.get(tk, 0) * series[tk][i] for tk in tks) for i in range(n)]
        port_vol = finance.stdev(port) * math.sqrt(252)
        high = [(tks[i], tks[j], corr_matrix[i][j]) for i in range(len(tks)) for j in range(i + 1, len(tks))
                if corr_matrix[i][j] is not None and corr_matrix[i][j] > 0.85]
        for a, b, c in high:
            add("baja", "correlacion", f"{a} y {b} tienen correlación alta ({c:.2f}): diversifican poco entre sí.")
        corr_tickers = tks
    else:
        corr_tickers = []
    var95 = (mv * 1.645 * port_vol / math.sqrt(12)) if port_vol else None  # pérdida mensual (normal, aproximada)

    stress = []
    for name, shocks in STRESS.items():
        loss = 0.0
        for p in pos:
            s = shocks.get(p["sector"], shocks.get(p["type"], shocks["default"]))
            if p["type"] in ("etf", "fund") and p["sector"] in ("Renta fija", "Monetario"):
                s = shocks.get("bond", 0.0)
            loss += (p["market_value_eur"] or 0) * s
        stress.append({"scenario": name, "loss_eur": loss, "loss_pct_total": loss / total if total else 0})

    fees_ratio = summ["fees_eur"] / summ["contributed_eur"] if summ["contributed_eur"] else 0
    ter = 0.0
    for p in pos:
        inst = db.q1("SELECT ter FROM instruments WHERE ticker=?", (p["ticker"],))
        if inst and inst["ter"] and mv:
            ter += inst["ter"] * (p["market_value_eur"] or 0) / mv
    return {
        "findings": findings, "limits": lim, "by_sector": by_sector, "by_country": by_country, "by_currency": by_ccy,
        "by_type": finance.group_weights(pos, "type"), "volatility": vol, "portfolio_volatility": port_vol,
        "var95_month_eur": var95, "correlation": {"tickers": corr_tickers, "matrix": corr_matrix},
        "stress": stress, "fees_paid_ratio": fees_ratio, "weighted_ter": ter,
        "method": ("Volatilidad y correlaciones con rendimientos diarios del último año (precios de cierre). VaR 95 % "
                   "mensual paramétrico (normal): aproximación que infravalora colas extremas. Escenarios de crisis "
                   "hipotéticos aplicados por sector/tipo; no son predicciones."),
    }
