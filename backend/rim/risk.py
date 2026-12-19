"""Agente de riesgos: análisis cuantitativo de la cartera, límites y fiscalidad española aproximada."""
from __future__ import annotations

from .fmt import eur, num, pct

import math
from datetime import date, timedelta

from . import coresat, db, finance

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
    # Núcleo + satélite (ver coresat.py). El tope del satélite sale del perfil mientras el titular no lo fije.
    "max_satellite_pct": coresat.DEFAULTS["max_satellite_pct"],
    "max_satellite_position_pct": coresat.DEFAULTS["max_satellite_position_pct"],
    "max_core_ter": coresat.DEFAULTS["max_core_ter"],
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
# Ejercicios anteriores: 2023-2024 (28 % desde 300.000 €) y 2021-2022 (26 % desde 200.000 €).
SAVINGS_BRACKETS_BY_YEAR = {
    2024: [(6000, 0.19), (50000, 0.21), (200000, 0.23), (300000, 0.27), (math.inf, 0.28)],
    2023: [(6000, 0.19), (50000, 0.21), (200000, 0.23), (300000, 0.27), (math.inf, 0.28)],
    2022: [(6000, 0.19), (50000, 0.21), (200000, 0.23), (math.inf, 0.26)],
    2021: [(6000, 0.19), (50000, 0.21), (200000, 0.23), (math.inf, 0.26)],
}


def _add_months(d: date, n: int) -> date:
    """Suma meses de fecha a fecha (31-dic + 2 meses = último día de febrero)."""
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(d.day, last))


def limits() -> dict:
    lim = {**DEFAULT_LIMITS, **db.get_setting("risk_limits", {})}
    pol = coresat.policy()   # el tope del satélite depende del perfil si no se ha fijado a mano
    lim.update({k: pol[k] for k in ("max_satellite_pct", "max_satellite_position_pct", "max_core_ter")})
    return lim


def spanish_savings_tax(base: float, year: int | None = None) -> float:
    if base <= 0:
        return 0.0
    tax, prev = 0.0, 0.0
    for top, rate in SAVINGS_BRACKETS_BY_YEAR.get(year, SAVINGS_BRACKETS):
        chunk = min(base, top) - prev
        if chunk <= 0:
            break
        tax += chunk * rate
        prev = top
    return tax


def savings_base(net_gains: float, capital_income: float) -> dict:
    """Integración y compensación en la base del ahorro (art. 49 LIRPF).

    Rendimientos del capital mobiliario (dividendos, intereses) y ganancias/pérdidas patrimoniales se integran
    por separado. El saldo negativo de un bloque solo compensa hasta el 25 % del saldo positivo del otro;
    el resto queda pendiente para los cuatro ejercicios siguientes.
    """
    g, r = float(net_gains or 0), float(capital_income or 0)
    offset = 0.0
    if g < 0 < r:
        offset = min(-g, 0.25 * r)
        base, pending = r - offset, -g - offset
    elif r < 0 < g:
        offset = min(-r, 0.25 * g)
        base, pending = g - offset, -r - offset
    else:
        base, pending = max(g, 0.0) + max(r, 0.0), -(min(g, 0.0) + min(r, 0.0))
    return {"base_eur": base, "offset_eur": offset, "pending_losses_eur": pending}


CARRY_YEARS = 4  # art. 49 LIRPF: los saldos negativos se compensan en los cuatro ejercicios siguientes


def carry_forward(year: int, gains_by_year: dict[int, float], income_by_year: dict[int, float],
                  prior_losses: dict[int, float] | None = None) -> dict:
    """Recorre los ejercicios hasta 'year' arrastrando los saldos negativos pendientes (art. 49 LIRPF).

    Cada año: primero se integra y compensa el propio ejercicio (savings_base); después los saldos negativos
    pendientes de los cuatro años anteriores, del más antiguo al más reciente, se compensan con el saldo positivo
    de ganancias y, si sobra, hasta el 25 % del saldo positivo de rendimientos (límite compartido con el del año).
    'prior_losses' son pérdidas pendientes de declaraciones anteriores a la plataforma, por año de origen.
    Simplificación: los saldos negativos de rendimientos se arrastran junto con los de ganancias.
    """
    prior = {int(k): float(v) for k, v in (prior_losses or {}).items() if float(v) > 0}
    years = sorted(set(gains_by_year) | set(income_by_year) | set(prior) | {year})
    carries: list[list] = []  # [año de origen, importe pendiente]
    res = None
    for y in range(years[0], year + 1):
        if y in prior:
            carries.append([y, prior[y]])
        expired = sum(c[1] for c in carries if y - c[0] > CARRY_YEARS)
        carries = [c for c in carries if y - c[0] <= CARRY_YEARS and c[1] > 1e-9]
        g, r = float(gains_by_year.get(y, 0.0)), float(income_by_year.get(y, 0.0))
        sb = savings_base(g, r)
        if g < 0 < r:
            gb, rb, cross = 0.0, r - sb["offset_eur"], 0.25 * r - sb["offset_eur"]
        elif r < 0 < g:
            gb, rb, cross = g - sb["offset_eur"], 0.0, 0.0
        else:
            gb, rb = max(g, 0.0), max(r, 0.0)
            cross = 0.25 * rb
        used = 0.0
        for c in [c for c in carries if c[0] < y]:
            a = min(c[1], gb); gb -= a; c[1] -= a; used += a
            b = min(c[1], cross, rb); rb -= b; cross -= b; c[1] -= b; used += b
        carries = [c for c in carries if c[1] > 1e-9]
        if sb["pending_losses_eur"] > 1e-9:
            same = next((c for c in carries if c[0] == y), None)  # p. ej. pérdidas previas indicadas del mismo año
            if same:
                same[1] += sb["pending_losses_eur"]
            else:
                carries.append([y, sb["pending_losses_eur"]])
        res = {"base_eur": gb + rb, "offset_eur": sb["offset_eur"], "carry_used_eur": used, "expired_eur": expired,
               "pending": [{"year": c[0], "amount_eur": c[1], "last_year": c[0] + CARRY_YEARS} for c in carries]}
    res["pending_losses_eur"] = sum(p["amount_eur"] for p in res["pending"])
    return res


def tax_report(realized: list[dict], dividends_eur: float, year: int, transactions: list[dict],
               income_by_year: dict[int, float] | None = None, prior_losses: dict[int, float] | None = None) -> dict:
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
        lo, hi = _add_months(d, -2).isoformat(), _add_months(d, 2).isoformat()
        # compras de valores homogéneos en los dos meses anteriores o posteriores (de fecha a fecha),
        # sin contar los lotes que se han vendido en esta misma operación
        rebuys = [t for t in transactions if (t["ticker"] or "").upper() == r["ticker"].upper() and t["side"] == "buy"
                  and lo <= t["date"][:10] <= hi and t["date"][:10] not in r["buy_dates"]]
        if rebuys:
            two_month.append({"ticker": r["ticker"], "date": r["date"], "loss_eur": r["gain_eur"],
                              "rebuy_dates": [t["date"][:10] for t in rebuys]})
    net = gains + losses
    gains_by_year: dict[int, float] = {}
    for r in realized:
        y = int(r["date"][:4])
        if y <= year:
            gains_by_year[y] = gains_by_year.get(y, 0.0) + r["gain_eur"]
    inc = {int(k): float(v) for k, v in (income_by_year or {}).items() if int(k) <= year}
    inc[year] = dividends_eur
    cf = carry_forward(year, gains_by_year, inc, prior_losses)
    return {
        "year": year, "realized_gains_eur": gains, "realized_losses_eur": losses, "net_eur": net,
        "dividends_eur": dividends_eur, "taxable_base_eur": cf["base_eur"], "loss_offset_eur": cf["offset_eur"],
        "carry_used_eur": cf["carry_used_eur"], "expired_losses_eur": cf["expired_eur"],
        "pending_losses_eur": cf["pending_losses_eur"], "pending_losses_by_year": cf["pending"],
        "prior_losses_eur": {str(k): float(v) for k, v in (prior_losses or {}).items()},
        "estimated_tax_eur": spanish_savings_tax(cf["base_eur"], year),
        "two_month_rule_warnings": two_month,
        "notes": [
            "Estimación orientativa de la base del ahorro (IRPF). No sustituye a un asesor fiscal ni a los datos fiscales de tu bróker.",
            "Coste calculado por FIFO e incluye comisiones de compra y venta.",
            "Las pérdidas netas solo compensan hasta el 25 % de los dividendos e intereses del año; el resto queda pendiente 4 años. "
            "Se arrastran las pérdidas de años anteriores registradas en la plataforma y las que indiques de declaraciones previas.",
            "Las pérdidas afectadas por la regla de los dos meses se avisan pero no se excluyen del cálculo: revísalas.",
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
    # Núcleo + satélite: límites de concentración de las ideas de corto y medio plazo
    cs = coresat.status(state, {r["ticker"]: r for r in db.q("SELECT * FROM instruments")})
    findings.extend(cs["breaches"])

    # Volatilidad, correlación y caída máxima a partir de precios históricos (1 año)
    cut = (date.today() - timedelta(days=400)).isoformat()
    rets = {}
    fx_missing: set[str] = set()
    fx_cache: dict[str, finance.Series | None] = {}
    for p in pos:
        rows = db.q("SELECT date, close FROM prices WHERE ticker=? AND date>=? ORDER BY date", (p["ticker"], cut))
        if len(rows) <= 30:
            continue
        # Precios convertidos a EUR: el riesgo de divisa forma parte del riesgo para un inversor en euros
        ccy, unit = finance.norm_ccy(p.get("currency") or "EUR", 1.0)
        if ccy == "EUR":
            rets[p["ticker"]] = {r["date"]: r["close"] * unit for r in rows}
            continue
        if ccy not in fx_cache:
            fr = db.q("SELECT date, per_eur FROM fx_rates WHERE currency=? AND date>=? ORDER BY date",
                      (ccy, (date.today() - timedelta(days=415)).isoformat()))
            fx_cache[ccy] = finance.Series([(r["date"], r["per_eur"]) for r in fr]) if len(fr) > 30 else None
        fs = fx_cache[ccy]
        if fs is None:
            fx_missing.add(ccy)
            rets[p["ticker"]] = {r["date"]: r["close"] * unit for r in rows}
        else:
            ser = {r["date"]: r["close"] * unit / fs.at(r["date"]) for r in rows if fs.at(r["date"])}
            if len(ser) > 30:
                rets[p["ticker"]] = ser
    vol = {}
    common = None
    for tk, ser in rets.items():
        common = set(ser) if common is None else common & set(ser)
    corr_matrix = []
    port_vol = None
    coverage = 0.0
    if rets and common and len(common) > 30:
        dates = sorted(common)
        series = {tk: finance.returns_from_prices([rets[tk][d] for d in dates]) for tk in rets}
        for tk, r in series.items():
            vol[tk] = finance.stdev(r) * math.sqrt(252)
        tks = list(series)
        for a in tks:
            corr_matrix.append([finance.correlation(series[a], series[b]) for b in tks])
        covered_mv = sum((p["market_value_eur"] or 0) for p in pos if p["ticker"] in series)
        coverage = covered_mv / mv if mv else 0.0
        # Pesos renormalizados sobre las posiciones con histórico: si no, la volatilidad saldría infravalorada
        weights = {p["ticker"]: (p["market_value_eur"] or 0) / covered_mv for p in pos if covered_mv and p["ticker"] in series}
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
    if fx_missing and vol:
        add("baja", "datos", f"Sin histórico de tipos de cambio para {', '.join(sorted(fx_missing))}: la volatilidad de esos "
                              "activos está en su divisa y no incluye el riesgo de cambio.")
    if port_vol and coverage < 0.999:
        add("media", "datos", f"La volatilidad y el VaR se han calculado con el {pct(coverage, 0)} de lo invertido "
                               "(faltan históricos del resto): son una aproximación parcial.")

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
        "by_type": finance.group_weights(pos, "type"), "volatility": vol, "portfolio_volatility": port_vol, "volatility_coverage": coverage, "core_satellite": cs,
        "var95_month_eur": var95, "correlation": {"tickers": corr_tickers, "matrix": corr_matrix},
        "stress": stress, "fees_paid_ratio": fees_ratio, "weighted_ter": ter,
        "method": ("Volatilidad y correlaciones con rendimientos diarios del último año (precios de cierre). VaR 95 % "
                   "mensual paramétrico (normal): aproximación que infravalora colas extremas. Escenarios de crisis "
                   "hipotéticos aplicados por sector/tipo; no son predicciones."),
    }
