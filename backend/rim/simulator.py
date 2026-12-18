"""Simulador de inversiones. Resultados SIMULADOS con hipótesis explícitas; no son previsiones ni garantías."""
from __future__ import annotations

import math
import random


def project(initial: float, monthly: float, years: int, annual_return: float, inflation: float = 0.02,
            ter: float = 0.0, contribution_fee_pct: float = 0.0, contribution_fee_fixed: float = 0.0,
            monthly_growth_of_contribution: float = 0.0) -> list[dict]:
    """Proyección determinista mensual. Comisión anual (TER) descontada de la rentabilidad."""
    months = int(years * 12)
    r_m = (1 + annual_return - ter) ** (1 / 12) - 1
    inf_m = (1 + inflation) ** (1 / 12) - 1
    v = initial * (1 - contribution_fee_pct) - (contribution_fee_fixed if initial > 0 else 0)
    contributed = initial
    fees = initial - v
    out = [{"month": 0, "value": v, "real_value": v, "contributed": contributed, "fees": fees}]
    c = monthly
    for m in range(1, months + 1):
        v *= 1 + r_m
        fees += v * (ter / 12)
        if c > 0:
            net = c * (1 - contribution_fee_pct) - contribution_fee_fixed
            fees += c - net
            v += net
            contributed += c
        if m % 12 == 0:
            c *= 1 + monthly_growth_of_contribution
        real = v / ((1 + inf_m) ** m)
        out.append({"month": m, "value": v, "real_value": real, "contributed": contributed, "fees": fees})
    return out


def monte_carlo(initial: float, monthly: float, years: int, annual_return: float, volatility: float,
                inflation: float = 0.02, ter: float = 0.0, contribution_fee_pct: float = 0.0,
                contribution_fee_fixed: float = 0.0, runs: int = 1000, seed: int = 42) -> dict:
    """Simulación lognormal mensual; percentiles P10/P50/P90 por año (valor nominal y real)."""
    rng = random.Random(seed)
    months = int(years * 12)
    mu = math.log(1 + annual_return - ter) / 12
    sig = volatility / math.sqrt(12)
    drift = mu  # media del factor anual = 1 + hipótesis; la mediana es menor (efecto de la volatilidad)
    inf_m = (1 + inflation) ** (1 / 12) - 1
    by_year: list[list[float]] = [[] for _ in range(years + 1)]
    finals, worst_dd = [], []
    for _ in range(runs):
        v = initial * (1 - contribution_fee_pct) - (contribution_fee_fixed if initial > 0 else 0)
        by_year[0].append(v)
        peak, mdd = v, 0.0
        for m in range(1, months + 1):
            v *= math.exp(drift - 0.5 * sig * sig + sig * rng.gauss(0, 1))
            v += max(monthly * (1 - contribution_fee_pct) - contribution_fee_fixed, 0) if monthly > 0 else 0
            peak = max(peak, v)
            if peak > 0:
                mdd = min(mdd, v / peak - 1)
            if m % 12 == 0:
                by_year[m // 12].append(v)
        finals.append(v)
        worst_dd.append(mdd)

    def pct(xs, p):
        s = sorted(xs)
        return s[min(int(p * (len(s) - 1)), len(s) - 1)] if s else 0

    contributed = [initial + monthly * 12 * y for y in range(years + 1)]
    rows = []
    for y in range(years + 1):
        defl = (1 + inf_m) ** (12 * y)
        rows.append({"year": y, "p10": pct(by_year[y], 0.10), "p50": pct(by_year[y], 0.50), "p90": pct(by_year[y], 0.90),
                     "p10_real": pct(by_year[y], 0.10) / defl, "p50_real": pct(by_year[y], 0.50) / defl,
                     "p90_real": pct(by_year[y], 0.90) / defl, "contributed": contributed[y]})
    prob_loss = sum(1 for f in finals if f < contributed[-1]) / runs
    return {"years": rows, "prob_below_contributed": prob_loss, "median_max_drawdown": pct(worst_dd, 0.5),
            "p10_max_drawdown": pct(worst_dd, 0.10), "runs": runs, "seed": seed}


def scenarios(params: dict) -> dict:
    p = {"initial": 10000.0, "monthly": 300.0, "years": 20, "inflation": 0.02, "ter": 0.002,
         "contribution_fee_pct": 0.0, "contribution_fee_fixed": 0.0, "volatility": 0.15,
         "returns": {"desfavorable": 0.02, "central": 0.06, "favorable": 0.085}}
    p.update({k: v for k, v in params.items() if v is not None})
    years = max(1, min(int(p["years"]), 60))
    out = {"params": p, "scenarios": {}, "kind": "SIMULACIÓN"}
    for name, r in p["returns"].items():
        series = project(p["initial"], p["monthly"], years, float(r), p["inflation"], p["ter"],
                         p["contribution_fee_pct"], p["contribution_fee_fixed"])
        yearly = [s for s in series if s["month"] % 12 == 0]
        out["scenarios"][name] = {"annual_return": r, "yearly": yearly, "final": series[-1]}
    out["monte_carlo"] = monte_carlo(p["initial"], p["monthly"], years, float(p["returns"].get("central", 0.06)),
                                     float(p["volatility"]), p["inflation"], p["ter"], p["contribution_fee_pct"],
                                     p["contribution_fee_fixed"], runs=int(params.get("runs") or 1000))
    out["disclaimer"] = ("Resultados simulados con hipótesis introducidas por el usuario. Rentabilidades pasadas no "
                         "garantizan rentabilidades futuras. No incluye impuestos salvo indicación.")
    return out
