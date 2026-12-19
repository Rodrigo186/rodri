"""Cartera núcleo + satélite.

- Núcleo: ETF o fondos indexados amplios y baratos (renta variable global, renta fija, monetario) para el largo plazo.
- Satélite: todo lo demás (acciones individuales, ETF sectoriales o temáticos): ideas de corto y medio plazo,
  con un tope sobre el patrimonio y otro por posición.

Solo calcula y avisa: nunca crea órdenes ni mueve dinero.
"""
from __future__ import annotations

from . import db, strategy
from .fmt import eur, pct

# Tope del satélite sobre el patrimonio total según la tolerancia al riesgo declarada en el perfil
SATELLITE_BY_TOLERANCE = {"baja": 0.10, "media": 0.20, "alta": 0.30}
DEFAULTS = {
    "max_satellite_pct": 0.20,            # se sustituye por el del perfil si el titular no lo ha fijado
    "max_satellite_position_pct": 0.05,   # cada idea satélite, como mucho el 5 % del patrimonio
    "max_core_ter": 0.003,                # el núcleo debe ser barato: TER ≤ 0,30 %
}
CORE_SECTORS = {"diversificado", "renta fija", "monetario", "global", "mixto"}


def _tolerance(profile: dict) -> str:
    t = str(profile.get("risk_tolerance") or "").lower()
    return "baja" if t.startswith("baj") else "alta" if t.startswith("alt") else "media"


def policy() -> dict:
    """Límites vigentes: los fijados por el titular en Riesgos o, si no, los que corresponden a su perfil."""
    saved = db.get_setting("risk_limits", {}) or {}
    prof = db.get_setting("profile", {}) or {}
    tol = _tolerance(prof)
    explicit = isinstance(saved.get("max_satellite_pct"), (int, float))
    sat = float(saved["max_satellite_pct"]) if explicit else SATELLITE_BY_TOLERANCE[tol]
    pos = saved.get("max_satellite_position_pct")
    ter = saved.get("max_core_ter")
    return {"max_satellite_pct": min(max(sat, 0.0), 1.0),
            "max_satellite_position_pct": float(pos) if isinstance(pos, (int, float)) else DEFAULTS["max_satellite_position_pct"],
            "max_core_ter": float(ter) if isinstance(ter, (int, float)) else DEFAULTS["max_core_ter"],
            "tolerance": tol,
            "source": "fijado por ti en Riesgos" if explicit else f"según tu tolerancia al riesgo ({tol})"}


def bucket(inst: dict | None) -> str:
    """«nucleo» para ETF y fondos amplios; «satelite» para el resto. El titular puede forzarlo en Ajustes (core_overrides)."""
    inst = inst or {}
    over = (db.get_setting("core_overrides", {}) or {}).get(str(inst.get("ticker") or "").upper())
    if over in ("nucleo", "satelite"):
        return over
    if inst.get("type") in ("etf", "fund") and str(inst.get("sector") or "").strip().lower() in CORE_SECTORS:
        return "nucleo"
    return "satelite"


def status(state: dict, instruments: dict[str, dict]) -> dict:
    """Reparto actual núcleo/satélite/efectivo, límites, incumplimientos y margen disponible para ideas satélite."""
    pol = policy()
    summ, pos = state["summary"], state["positions"]
    total = summ.get("total_eur") or 0.0
    rows, core, sat = [], 0.0, 0.0
    for p in pos:
        mv = p.get("market_value_eur") or 0.0
        inst = instruments.get(p["ticker"]) or {"ticker": p["ticker"], "type": p.get("type"), "sector": p.get("sector")}
        b = bucket({**inst, "ticker": p["ticker"]})
        core, sat = (core + mv, sat) if b == "nucleo" else (core, sat + mv)
        rows.append({"ticker": p["ticker"], "name": p.get("name"), "bucket": b, "value_eur": mv,
                     "weight": mv / total if total else 0.0, "ter": inst.get("ter"), "type": inst.get("type")})
    cash = summ.get("cash_eur") or 0.0
    w = (lambda v: v / total if total else 0.0)
    breaches = []

    def add(level, message, ticker=None):
        breaches.append({"level": level, "kind": "nucleo-satelite", "message": message, "ticker": ticker})

    if total > 0:
        if w(sat) > pol["max_satellite_pct"] + 1e-9:
            add("alta", f"La parte satélite (acciones e ideas concretas) pesa {pct(w(sat), 1)} del patrimonio y tu límite es "
                        f"{pct(pol['max_satellite_pct'], 0)} ({pol['source']}). Sobran {eur(sat - pol['max_satellite_pct'] * total, 0)}: "
                        "no añadas más ideas y valora reducir o reforzar el núcleo.")
        for r in rows:
            if r["bucket"] == "satelite" and r["weight"] > pol["max_satellite_position_pct"] + 1e-9:
                add("media", f"{r['ticker']} es una posición satélite y pesa {pct(r['weight'], 1)} del patrimonio "
                             f"(límite por idea {pct(pol['max_satellite_position_pct'], 0)}).", r["ticker"])
            if r["bucket"] == "nucleo" and r["ter"] is not None and r["ter"] > pol["max_core_ter"] + 1e-9:
                add("baja", f"{r['ticker']} está en el núcleo con un coste anual (TER) del {pct(r['ter'], 2)}, superior al "
                            f"{pct(pol['max_core_ter'], 2)} fijado para el núcleo.", r["ticker"])
        if sat > 0 and core <= 0:
            add("media", "No tienes núcleo: todo lo invertido son posiciones satélite. El núcleo de ETF indexados baratos "
                         "es lo que da diversificación y estabilidad a largo plazo.")
    room = max(0.0, pol["max_satellite_pct"] * total - sat)
    return {"policy": pol, "total_eur": total, "core_eur": core, "satellite_eur": sat, "cash_eur": cash,
            "core_pct": w(core), "satellite_pct": w(sat), "cash_pct": w(cash), "positions": rows, "breaches": breaches,
            "satellite_room_eur": room, "satellite_position_max_eur": pol["max_satellite_position_pct"] * total,
            "within_limits": not any(b["level"] in ("alta", "media") for b in breaches)}


def core_plan(profile: dict, total_eur: float, pol: dict | None = None) -> dict:
    """Núcleo propuesto: la cartera modelo que encaja con el perfil, sin la parte de acciones individuales."""
    pol = pol or policy()
    plan = strategy.build({**profile, "budget_eur": total_eur, "liquidity_reserve_eur": 0})
    key = profile.get("model") if profile.get("model") in strategy.MODELS else plan["fit"]
    alloc = {k: v for k, v in strategy.MODELS[key]["alloc"].items() if k != "rv_satelite"}
    s = sum(alloc.values()) or 1.0
    core_share = 1.0 - pol["max_satellite_pct"]
    lines, ter = [], 0.0
    for cls, wt in alloc.items():
        v = strategy.VEHICLES[cls][0]
        in_core = wt / s
        ter += in_core * v["ter"]
        lines.append({"class": cls, "class_name": strategy.ASSET_CLASSES[cls]["name"], "weight_in_core": in_core,
                      "weight_min_total": in_core * core_share, "amount_min_eur": in_core * core_share * total_eur,
                      "vehicle": v, "alternatives": strategy.VEHICLES[cls][1:]})
    return {"model": key, "model_label": strategy.MODELS[key]["label"], "core_min_pct": core_share,
            "satellite_max_pct": pol["max_satellite_pct"], "lines": lines, "weighted_ter": ter,
            "note": ("Propuesta orientativa basada en tu perfil. Los vehículos son ejemplos de ETF UCITS de bajo coste: "
                     "verifica ISIN, TER y disponibilidad en el documento KID y en tu bróker. En España los fondos indexados "
                     "permiten traspasos sin tributar; los ETF no.")}
