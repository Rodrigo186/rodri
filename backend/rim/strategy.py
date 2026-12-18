"""Agente de carteras: carteras modelo a largo plazo (conservadora, equilibrada, agresiva) adaptadas al perfil.

Las rentabilidades son HIPÓTESIS a largo plazo, nominales en EUR y antes de impuestos, no previsiones.
Los vehículos son ejemplos de fondos UCITS habituales en España: verifica ISIN, TER y disponibilidad
en el documento KID y en tu bróker antes de invertir.
"""
from __future__ import annotations

import math

from . import simulator

ASSET_CLASSES = {
    "rv_global": {"name": "Renta variable global (desarrollados)", "ret": (0.03, 0.06, 0.085), "vol": 0.15, "dd": -0.50},
    "rv_emergentes": {"name": "Renta variable emergentes", "ret": (0.03, 0.065, 0.09), "vol": 0.20, "dd": -0.60},
    "rv_satelite": {"name": "Acciones individuales de calidad (satélite)", "ret": (0.0, 0.065, 0.11), "vol": 0.28, "dd": -0.65},
    "rf_global": {"name": "Renta fija global cubierta a EUR", "ret": (0.015, 0.03, 0.04), "vol": 0.05, "dd": -0.17},
    "rf_euro_gob": {"name": "Deuda pública zona euro", "ret": (0.015, 0.028, 0.04), "vol": 0.06, "dd": -0.20},
    "monetario": {"name": "Monetario EUR", "ret": (0.012, 0.02, 0.025), "vol": 0.005, "dd": 0.0},
}

VEHICLES = {
    "rv_global": [
        {"name": "Vanguard FTSE All-World UCITS ETF (Acc)", "ticker": "VWCE", "yahoo": "VWCE.DE", "isin": "IE00BK5BQT80", "ter": 0.0019, "type": "etf"},
        {"name": "iShares Core MSCI World UCITS ETF (Acc)", "ticker": "EUNL", "yahoo": "EUNL.DE", "isin": "IE00B4L5Y983", "ter": 0.0020, "type": "etf"},
        {"name": "Vanguard Global Stock Index Fund EUR Acc (fondo indexado, traspasable)", "ticker": None, "isin": "IE00B03HD191", "ter": 0.0018, "type": "fund"},
    ],
    "rv_emergentes": [
        {"name": "iShares Core MSCI EM IMI UCITS ETF (Acc)", "ticker": "IS3N", "yahoo": "IS3N.DE", "isin": "IE00BKM4GZ66", "ter": 0.0018, "type": "etf"},
    ],
    "rf_global": [
        {"name": "iShares Core Global Aggregate Bond UCITS ETF EUR Hedged (Acc)", "ticker": "AGGH", "yahoo": None, "isin": "IE00BDBRDM35", "ter": 0.0010, "type": "etf"},
    ],
    "rf_euro_gob": [
        {"name": "iShares Core € Govt Bond UCITS ETF (Dist)", "ticker": "IEGA", "yahoo": None, "isin": "IE00B4WXJJ64", "ter": 0.0007, "type": "etf"},
    ],
    "monetario": [
        {"name": "Xtrackers II EUR Overnight Rate Swap UCITS ETF 1C", "ticker": "XEON", "yahoo": "XEON.DE", "isin": "LU0290358497", "ter": 0.0010, "type": "etf"},
    ],
    "rv_satelite": [
        {"name": "Selección de empresas del Centro de Oportunidades (máx. 3 % cada una)", "ticker": None, "isin": None, "ter": 0.0, "type": "stock"},
    ],
}

MODELS = {
    "conservadora": {"label": "Conservadora", "alloc": {"rv_global": 0.30, "rf_global": 0.30, "rf_euro_gob": 0.20, "monetario": 0.20},
                     "for": "Prioriza estabilidad; horizonte ≥ 5 años; tolera caídas moderadas."},
    "equilibrada": {"label": "Equilibrada", "alloc": {"rv_global": 0.50, "rv_emergentes": 0.10, "rf_global": 0.25, "monetario": 0.15},
                    "for": "Crecimiento con amortiguación; horizonte ≥ 10 años."},
    "agresiva": {"label": "Agresiva", "alloc": {"rv_global": 0.65, "rv_emergentes": 0.12, "rv_satelite": 0.15, "rf_global": 0.05, "monetario": 0.03},
                 "for": "Máximo crecimiento esperado; horizonte ≥ 15 años; asume caídas del 40-55 %."},
}

CORR = 0.8  # correlación simplificada entre clases de renta variable; 0.1 entre RV y RF


def portfolio_stats(alloc: dict[str, float]) -> dict:
    rets = [sum(w * ASSET_CLASSES[k]["ret"][i] for k, w in alloc.items()) for i in range(3)]
    keys = list(alloc)
    var = 0.0
    for a in keys:
        for b in keys:
            ca = ASSET_CLASSES[a]; cb = ASSET_CLASSES[b]
            if a == b:
                rho = 1.0
            elif a.startswith("rv") and b.startswith("rv"):
                rho = CORR
            elif a == "monetario" or b == "monetario":
                rho = 0.0
            elif a.startswith("rf") and b.startswith("rf"):
                rho = 0.7
            else:
                rho = 0.1
            var += alloc[a] * alloc[b] * ca["vol"] * cb["vol"] * rho
    dd = sum(w * ASSET_CLASSES[k]["dd"] for k, w in alloc.items())
    return {"ret_desfavorable": rets[0], "ret_central": rets[1], "ret_favorable": rets[2],
            "volatility": math.sqrt(var), "historical_like_drawdown": dd}


def build(profile: dict) -> dict:
    budget = float(profile.get("budget_eur") or 0)
    monthly = float(profile.get("monthly_eur") or 0)
    horizon = int(profile.get("horizon_years") or 10)
    reserve = float(profile.get("liquidity_reserve_eur") or 0)
    investable = max(budget - reserve, 0)
    inflation = 0.02
    out = {"investable_eur": investable, "reserve_eur": reserve, "monthly_eur": monthly, "horizon_years": horizon,
           "models": [], "assumptions": {k: {"name": v["name"], "returns": v["ret"], "volatility": v["vol"],
                                              "drawdown": v["dd"]} for k, v in ASSET_CLASSES.items()},
           "inflation": inflation}
    for key, m in MODELS.items():
        st = portfolio_stats(m["alloc"])
        ter = 0.0
        lines = []
        for cls, w in m["alloc"].items():
            v = VEHICLES[cls][0]
            ter += w * v["ter"]
            lines.append({"class": cls, "class_name": ASSET_CLASSES[cls]["name"], "weight": w, "amount_eur": investable * w,
                          "monthly_eur": monthly * w, "vehicle": v, "alternatives": VEHICLES[cls][1:]})
        horizons = {}
        for y in sorted({1, 3, 5, 10, 20, horizon}):
            horizons[y] = {}
            for i, name in enumerate(("desfavorable", "central", "favorable")):
                r = [st["ret_desfavorable"], st["ret_central"], st["ret_favorable"]][i]
                s = simulator.project(investable, monthly, y, r, inflation, ter)
                horizons[y][name] = {"value": s[-1]["value"], "real_value": s[-1]["real_value"],
                                     "contributed": s[-1]["contributed"], "fees": s[-1]["fees"]}
        mc = simulator.monte_carlo(investable, monthly, horizon, st["ret_central"], st["volatility"], inflation, ter, runs=600)
        out["models"].append({
            "key": key, "label": m["label"], "suitable_for": m["for"], "lines": lines, "stats": st, "weighted_ter": ter,
            "annual_cost_eur": investable * ter, "horizons": horizons, "monte_carlo": mc,
            "worst_case_loss_eur": investable * st["historical_like_drawdown"],
            "risks": _risks(key),
        })
    risk_pref = (profile.get("risk_tolerance") or "").lower()
    out["fit"] = ("conservadora" if risk_pref.startswith("baj") or horizon < 7 else
                  "agresiva" if risk_pref.startswith("alt") and horizon >= 15 else "equilibrada")
    out["fit_note"] = ("Encaje orientativo según tu tolerancia declarada y horizonte; no es una recomendación personalizada "
                       "regulada. La decisión final es tuya.")
    out["disclaimer"] = ("Hipótesis a largo plazo, nominales en EUR, antes de impuestos, basadas en primas de riesgo "
                         "históricas aproximadas. No garantizan rendimientos. Verifica cada vehículo en su KID.")
    if horizon < 3:
        out["fit_note"] += (" Con horizontes inferiores a 3 años la renta variable puede no recuperarse de una caída: el dinero "
                            "que vayas a necesitar en ese plazo encaja mejor en monetario o renta fija a corto.")
    return out


def _risks(key: str) -> list[str]:
    base = ["Riesgo de mercado: el valor puede caer y tardar años en recuperarse.",
            "Riesgo de divisa en la parte de renta variable no cubierta (USD y otras).",
            "Riesgo de inflación sobre la parte de renta fija y monetario."]
    if key == "conservadora":
        base.append("Riesgo de tipos de interés: la renta fija pierde valor si suben los tipos (2022: -15 % a -20 %).")
    if key in ("equilibrada", "agresiva"):
        base.append("Emergentes: riesgo político y regulatorio, mayor volatilidad.")
    if key == "agresiva":
        base.append("Acciones individuales: riesgo específico; una empresa puede perder la mayor parte de su valor.")
        base.append("Comportamiento: caídas del 40-55 % exigen no vender en pánico.")
    return base
