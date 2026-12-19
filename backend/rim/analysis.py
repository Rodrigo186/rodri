"""Agente financiero: análisis fundamental a partir de datos oficiales (SEC EDGAR) y cotizaciones.

Todas las cifras proceden de la base local (rellenada desde fuentes citadas). Si falta un dato se
devuelve None y la interfaz muestra 'n/d'. Los escenarios son modelos con hipótesis explícitas.
"""
from __future__ import annotations

from datetime import date

from . import db, finance
from .data import fx

ADR_RATIO = {"TSM": 5.0}  # 1 ADR de TSMC = 5 acciones ordinarias


def series(ticker: str, metric: str) -> list[dict]:
    return db.q("SELECT period_end, fy, value, unit, source, filed, form FROM fundamentals WHERE ticker=? AND metric=? ORDER BY period_end",
                (ticker, metric))


def _last(rows):
    return rows[-1] if rows else None


def _cagr(rows, years):
    if len(rows) < 2:
        return None
    last = rows[-1]
    target = date.fromisoformat(last["period_end"]).year - years
    first = next((r for r in rows if date.fromisoformat(r["period_end"]).year == target), None)
    if not first:
        return None
    return finance.cagr(first["value"], last["value"], years)


def fundamentals(ticker: str) -> dict:
    m = {k: series(ticker, k) for k in ("revenue", "gross_profit", "operating_income", "net_income", "eps_diluted",
                                        "ocf", "capex", "total_assets", "total_liabilities", "equity", "cash",
                                        "long_term_debt", "shares_diluted", "dividends_per_share", "rnd")}
    adjust_for_splits(ticker, m)
    if not m["revenue"] and not m["net_income"]:
        return {"available": False, "ticker": ticker,
                "reason": "Sin datos fundamentales en la base local. Sincroniza desde SEC EDGAR (solo emisores registrados en la SEC)."}
    years = sorted({r["period_end"] for r in m["revenue"] + m["net_income"]})[-10:]
    def val(k, pe):
        r = next((x for x in m[k] if x["period_end"] == pe), None)
        return r["value"] if r else None
    table = []
    for pe in years:
        rev, ni, op, ocf, capex = (val("revenue", pe), val("net_income", pe), val("operating_income", pe),
                                   val("ocf", pe), val("capex", pe))
        eq = val("equity", pe)
        fcf = (ocf - capex) if (ocf is not None and capex is not None) else None
        table.append({"period_end": pe, "revenue": rev, "gross_profit": val("gross_profit", pe), "operating_income": op,
                      "net_income": ni, "eps_diluted": val("eps_diluted", pe), "ocf": ocf, "capex": capex, "fcf": fcf,
                      "equity": eq, "cash": val("cash", pe), "long_term_debt": val("long_term_debt", pe),
                      "dividends_per_share": val("dividends_per_share", pe), "rnd": val("rnd", pe),
                      "net_margin": (ni / rev) if (ni is not None and rev) else None,
                      "operating_margin": (op / rev) if (op is not None and rev) else None,
                      "fcf_margin": (fcf / rev) if (fcf is not None and rev) else None,
                      "roe": (ni / eq) if (ni is not None and eq and eq > 0) else None})
    unit = (_last(m["revenue"]) or _last(m["net_income"]))["unit"]
    last = table[-1]
    ratios = {
        "revenue_cagr_3y": _cagr(m["revenue"], 3), "revenue_cagr_5y": _cagr(m["revenue"], 5),
        "revenue_cagr_10y": _cagr(m["revenue"], 10), "eps_cagr_5y": _cagr(m["eps_diluted"], 5),
        "net_margin": last["net_margin"], "operating_margin": last["operating_margin"], "fcf_margin": last["fcf_margin"],
        "roe": last["roe"],
        "net_cash": (last["cash"] - (last["long_term_debt"] or 0)) if last["cash"] is not None else None,
        "debt_to_equity": (last["long_term_debt"] / last["equity"]) if (last["long_term_debt"] is not None and last["equity"] and last["equity"] > 0) else None,
    }
    val_ = valuation(ticker, table, m, unit)
    sources = sorted({r["source"] for k in m for r in m[k]})
    filed = max((r["filed"] or "" for k in m for r in m[k]), default=None)
    return {"available": True, "ticker": ticker, "unit": unit, "table": table, "ratios": ratios, "valuation": val_,
            "sources": sources, "last_filed": filed, "source_label": "SEC EDGAR (XBRL companyfacts)"}


def split_factor_since(ticker: str, since: str | None, splits: list[dict] | None = None) -> float:
    """Factor acumulado de los splits posteriores a una fecha (10 en un 10 por 1; 0,1 en un contrasplit 1 por 10).

    El número de acciones de un informe anual es anterior a los splits que ocurren después de presentarlo,
    mientras que la cotización de hoy ya es posterior: sin este ajuste la capitalización saldría mal por ese factor.
    """
    if not since:
        return 1.0
    if splits is None:
        splits = db.q("SELECT date, ratio FROM splits WHERE ticker=?", (ticker,))
    f, today = 1.0, date.today().isoformat()
    for r in splits:
        if since[:10] < r["date"] <= today and r["ratio"] and r["ratio"] > 0:
            f *= r["ratio"]
    return f


def adjust_for_splits(ticker: str, m: dict) -> None:
    """Pone en acciones de hoy las cifras por acción (BPA, dividendo) y el número de acciones de informes antiguos."""
    splits = db.q("SELECT date, ratio FROM splits WHERE ticker=?", (ticker,))
    if not splits:
        return
    for k, per_share in (("eps_diluted", True), ("dividends_per_share", True), ("shares_diluted", False)):
        for r in m.get(k) or []:
            f = split_factor_since(ticker, r.get("filed") or r["period_end"], splits)
            if f != 1.0:
                r["value"] = r["value"] / f if per_share else r["value"] * f
                r["split_factor"] = f


def valuation(ticker: str, table: list[dict], m: dict, unit: str) -> dict:
    q = db.q1("SELECT price, currency, ts FROM quotes WHERE ticker=?", (ticker,))
    shares = _last(m["shares_diluted"])
    last = table[-1]
    if not q or not shares or not unit:
        return {"available": False, "reason": "Falta cotización o número de acciones."}
    rates = fx.latest()
    pccy, price = finance.norm_ccy(q["currency"], q["price"])
    if pccy not in rates or unit not in rates:
        return {"available": False, "reason": f"Sin tipo de cambio del BCE para convertir {unit}/{pccy}."}
    ratio = ADR_RATIO.get(ticker, 1.0)
    # precio por acción ordinaria en la divisa de los estados financieros
    price_eur = price / rates[pccy] / ratio
    price_fin = price_eur * rates[unit]
    # Splits posteriores a la presentación del informe del que sale el número de acciones
    # (fundamentals() ya ha ajustado «shares» y las cifras por acción con adjust_for_splits)
    split = shares.get("split_factor", 1.0)
    mcap = price_fin * shares["value"]
    out = {"available": True, "price": price, "price_currency": pccy, "fin_currency": unit, "adr_ratio": ratio,
           "split_factor": split, "shares_used": shares["value"],
           "market_cap_fin": mcap, "market_cap_eur": mcap / rates.get(unit, 1.0), "as_of": q["ts"],
           "fiscal_period_end": last["period_end"],
           "stale_fundamentals": (date.today() - date.fromisoformat(last["period_end"])).days > 456}
    if last["net_income"]:
        out["pe"] = mcap / last["net_income"] if last["net_income"] > 0 else None
    if last["fcf"]:
        out["fcf_yield"] = last["fcf"] / mcap
    if last["revenue"]:
        out["ps"] = mcap / last["revenue"]
    if last["dividends_per_share"]:
        out["dividend_yield"] = last["dividends_per_share"] / price_fin
    out["scenarios"] = scenarios(ticker, last, mcap, m)
    return out


def scenarios(ticker: str, last: dict, mcap: float, m: dict) -> dict:
    """Modelo de beneficio a 10 años: crecimiento anual del flujo de caja libre + múltiplo de salida.

    Rentabilidad anual implícita = ((FCF_0·(1+g)^10·múltiplo) / capitalización_hoy)^(1/10) − 1
    (excluye dividendos y recompras; supone número de acciones constante).
    """
    base = last["fcf"] if (last["fcf"] and last["fcf"] > 0) else (last["net_income"] if last["net_income"] and last["net_income"] > 0 else None)
    if not base or mcap <= 0:
        return {"available": False, "reason": "Flujo de caja libre y beneficio no positivos: el modelo no aplica."}
    hist = _cagr(m["revenue"], 5)
    h = hist if hist is not None else 0.05
    params = {
        "desfavorable": {"growth": max(min(h * 0.4, 0.06), -0.02), "multiple": 12},
        "central": {"growth": max(min(h * 0.7, 0.12), 0.0), "multiple": 18},
        "favorable": {"growth": max(min(h, 0.20), 0.02), "multiple": 25},
    }
    res = {}
    for k, p in params.items():
        fut = base * (1 + p["growth"]) ** 10 * p["multiple"]
        res[k] = {**p, "future_value": fut, "implied_annual_return": (fut / mcap) ** (1 / 10) - 1}
    return {"available": True, "base_metric": "FCF" if base == last["fcf"] else "beneficio neto", "base_value": base,
            "historic_revenue_cagr_5y": hist, "scenarios": res,
            "method": ("Crecimiento anual durante 10 años derivado del crecimiento histórico de ingresos a 5 años "
                       "(desfavorable 40 %, central 70 %, favorable 100 %, con topes) y múltiplo de salida sobre "
                       "FCF/beneficio (12×, 18×, 25×). Hipótesis simplificadas, no previsiones.")}


def dividends(ticker: str) -> list[dict]:
    return db.q("SELECT date, amount, currency, source FROM dividends WHERE ticker=? ORDER BY date DESC LIMIT 80", (ticker,))


def filings(ticker: str) -> list[dict]:
    return db.q("SELECT form, filed, period, url, description FROM filings WHERE ticker=? ORDER BY filed DESC LIMIT 25", (ticker,))
