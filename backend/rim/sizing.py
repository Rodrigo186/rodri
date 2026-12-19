"""Tamaño de posición, stop, objetivo y revisión de salidas para la ficha de cada activo.

Todo son PROPUESTAS calculadas con reglas fijas y datos pasados; nunca se crea ni se ejecuta una orden.
Método (skills position-sizer, exit-manager y volatility-target-sizer, adaptadas a RIM):
- Se arriesga una fracción fija del patrimonio por idea (0,5 %, 1 % o 1,5 % según la tolerancia del perfil):
  acciones = riesgo en euros ÷ (precio de entrada − stop).
- El stop se coloca por volatilidad (múltiplo del rango medio diario) o por estructura (soporte, media de 200),
  dentro de unos márgenes por horizonte.
- El importe resultante se recorta con los límites de la cartera: tope por posición (reducido si el activo es muy
  volátil), tope de la parte satélite, efectivo disponible y límite por orden.
"""
from __future__ import annotations

import math
from datetime import date

from . import coresat, db, finance, orders, risk, state, technical
from .data import fx
from .fmt import eur, num, pct

RISK_PER_TRADE = {"baja": 0.005, "media": 0.010, "alta": 0.015}
VOL_REFERENCE = 0.20   # por encima de esta volatilidad anual el tope por posición se reduce en proporción
HORIZONS = {
    "corto": {"label": "Corto plazo (1-3 meses)", "atr_mult": 2.5, "min_stop": 0.04, "max_stop": 0.10, "target_r": 2.0, "timeout_days": 90},
    "medio": {"label": "Medio plazo (3-12 meses)", "atr_mult": 4.0, "min_stop": 0.07, "max_stop": 0.18, "target_r": 2.5, "timeout_days": 365},
    "largo": {"label": "Largo plazo (> 1 año)", "atr_mult": 8.0, "min_stop": 0.15, "max_stop": 0.30, "target_r": 3.0, "timeout_days": None},
}
DISCLAIMER = ("PROPUESTA calculada con reglas fijas y datos pasados; no es una orden ni una recomendación personalizada. "
              "Un stop no garantiza el precio de salida (huecos de apertura). Decides y ejecutas tú en tu bróker.")


def _price_eur(ticker: str, inst: dict) -> tuple[float, str, float] | None:
    """(precio en su divisa, divisa, EUR por unidad de precio cotizado)."""
    q = db.q1("SELECT price, currency FROM quotes WHERE ticker=?", (ticker,))
    if not q or not q["price"]:
        return None
    raw = q["currency"] or inst.get("currency") or "EUR"
    ccy, unit = finance.norm_ccy(raw, 1.0)
    per = fx.latest().get(ccy)
    if not per:
        return None
    return float(q["price"]), raw, unit / per


def stop_level(price: float, ind: dict, horizon: str) -> dict:
    """Stop propuesto: el candidato más cercano al precio que respete los márgenes del horizonte."""
    h = HORIZONS[horizon]
    cands = []
    atr = ind.get("atr14")
    if atr:
        cands.append((price - h["atr_mult"] * atr, f"{num(h['atr_mult'], 1)} veces el rango medio diario de 14 sesiones"))
    if horizon == "corto" and ind.get("support_60d"):
        cands.append((ind["support_60d"] * 0.99, "un 1 % por debajo del mínimo de 60 sesiones (soporte)"))
    if horizon in ("medio", "largo") and ind.get("sma200"):
        cands.append((ind["sma200"] * 0.97, "un 3 % por debajo de la media de 200 sesiones"))
    valid = [(s, m) for s, m in cands if h["min_stop"] <= (price - s) / price <= h["max_stop"]]
    if valid:
        s, method = max(valid)
    else:
        raw = (price - cands[0][0]) / price if cands else h["min_stop"]
        d = min(max(raw, h["min_stop"]), h["max_stop"])
        s = price * (1 - d)
        method = (f"distancia ajustada al margen del horizonte ({pct(h['min_stop'], 0)}-{pct(h['max_stop'], 0)}); "
                  "los niveles técnicos quedaban demasiado cerca o demasiado lejos")
    return {"stop": s, "stop_pct": (price - s) / price, "method": method}


def _context(ticker: str) -> dict:
    inst = db.q1("SELECT * FROM instruments WHERE ticker=?", (ticker,)) or {"ticker": ticker}
    st = state.current()
    prof = db.get_setting("profile", {}) or {}
    lim = risk.limits()
    cs = coresat.status(st, state.instruments())
    held = next((p for p in st["positions"] if p["ticker"] == ticker), None)
    return {"inst": inst, "state": st, "profile": prof, "limits": lim, "coresat": cs, "held": held,
            "bucket": coresat.bucket({**inst, "ticker": ticker}), "tolerance": cs["policy"]["tolerance"]}


def _satellite_plan(ticker: str, horizon: str, ctx: dict, tech: dict, px: tuple) -> dict:
    h = HORIZONS[horizon]
    price, ccy, eur_per_unit = px
    ind = tech["indicators"]
    total = ctx["state"]["summary"]["total_eur"] or 0.0
    cash = ctx["state"]["summary"]["cash_eur"] or 0.0
    lim, cs, inst = ctx["limits"], ctx["coresat"], ctx["inst"]
    sl = stop_level(price, ind, horizon)
    risk_pct = RISK_PER_TRADE[ctx["tolerance"]]
    risk_budget = total * risk_pct
    risk_per_share = (price - sl["stop"]) * eur_per_unit
    price_eur = price * eur_per_unit
    held_eur = (ctx["held"] or {}).get("market_value_eur") or 0.0
    vol = ind.get("vol_1y")
    vol_scale = min(1.0, VOL_REFERENCE / vol) if vol and vol > 0 else 1.0
    is_fund = inst.get("type") in ("etf", "fund")
    cap_pos = (lim["max_etf_position_pct"] if is_fund else lim["max_position_pct"]) * vol_scale * total
    pending = sum(o["est_total_eur"] + o["est_fees_eur"] for o in db.q(
        "SELECT est_total_eur, est_fees_eur FROM orders WHERE side='buy' AND status IN ('pendiente','aprobada_manual','enviada')"))
    caps = [
        ("riesgo por operación", risk_budget / risk_per_share * price_eur if risk_per_share > 0 else 0.0,
         f"arriesgar como mucho el {pct(risk_pct, 1)} del patrimonio ({eur(risk_budget, 0)}) si salta el stop"),
        ("tope por posición", cap_pos - held_eur,
         f"{pct((lim['max_etf_position_pct'] if is_fund else lim['max_position_pct']), 0)} del patrimonio por posición"
         + (f", reducido al {pct(vol_scale, 0)} por su volatilidad ({pct(vol, 0)} anual)" if vol_scale < 0.999 else "")),
        ("tope por idea satélite", cs["satellite_position_max_eur"] - held_eur,
         f"cada idea satélite, como mucho el {pct(cs['policy']['max_satellite_position_pct'], 0)} del patrimonio"),
        ("margen de la parte satélite", cs["satellite_room_eur"],
         f"la parte satélite no puede pasar del {pct(cs['policy']['max_satellite_pct'], 0)} del patrimonio ({cs['policy']['source']})"),
        ("efectivo disponible", cash - pending - lim["min_cash_eur"], "efectivo menos compras pendientes y efectivo mínimo"),
        ("límite por orden", lim["max_order_eur"], "importe máximo por operación fijado en Riesgos"),
    ]
    sector = inst.get("sector") or "Sin clasificar"
    sector_note = None
    if (inst.get("type") or "stock") == "stock" and sector == "Sin clasificar":
        sector_note = "No tiene sector asignado: no se ha podido aplicar el límite por sector."
    elif (inst.get("type") or "stock") == "stock" and sector != "Diversificado":
        # igual que el control de órdenes: sector (incluida esta posición) sobre el patrimonio tras comisiones
        in_sector = sum(p["market_value_eur"] or 0 for p in ctx["state"]["positions"] if p.get("sector") == sector)
        room = lim["max_sector_pct"] * total - in_sector
        room = lim["max_sector_pct"] * (total - orders.estimate_fees(max(room, 0.0), finance.norm_ccy(ccy, 1.0)[0])) - in_sector
        caps.append(("tope por sector", room,
                     f"el sector {sector} no puede pasar del {pct(lim['max_sector_pct'], 0)} del patrimonio "
                     f"(ahora {pct(in_sector / total if total else 0, 1)})"))
    name, amount, why = min(caps, key=lambda c: c[1])
    amount = max(amount, 0.0)
    shares = math.floor(amount / price_eur + 1e-9) if price_eur > 0 else 0
    invest = shares * price_eur
    fees = orders.estimate_fees(invest, finance.norm_ccy(ccy, 1.0)[0]) if shares else 0.0
    target = price + h["target_r"] * (price - sl["stop"])
    hz = (tech.get("horizons") or {}).get(horizon) or {}
    notes = [sector_note] if sector_note else []
    if shares == 0:
        notes.append("Con los límites actuales no cabe ni una acción: " + why + ".")
    if hz.get("p90") is not None and (target / price - 1) > hz["p90"]:
        notes.append(f"El objetivo (+{pct(target / price - 1, 1)}) supera el mejor 10 % histórico a {hz.get('label')} "
                     f"(+{pct(hz['p90'], 1)}): es ambicioso; un objetivo más cercano sería {num(price * (1 + hz['p90']), 2)}.")
    if hz.get("prob_loss") is not None:
        notes.append(f"Históricamente, a {hz.get('label')} este activo terminó en pérdidas el {pct(hz['prob_loss'], 0)} de las veces "
                     f"(P10 {pct(hz.get('p10'), 1)}, mediana {pct(hz.get('p50'), 1)}, P90 {pct(hz.get('p90'), 1)}).")
    if ind.get("rsi14") is not None and ind["rsi14"] >= 70:
        notes.append(f"RSI {ind['rsi14']:.0f} (sobrecompra): entrar ahora tiene más riesgo de corrección a corto plazo.")
    return {
        "kind": "satelite", "horizon": horizon, "label": h["label"], "currency": ccy,
        "entry": price, "stop": sl["stop"], "stop_pct": sl["stop_pct"], "stop_method": sl["method"],
        "target": target, "target_pct": target / price - 1, "reward_risk": h["target_r"], "timeout_days": h["timeout_days"],
        "risk_pct": risk_pct, "risk_budget_eur": risk_budget, "shares": shares, "amount_eur": invest, "est_fees_eur": fees,
        "loss_if_stop_eur": shares * risk_per_share + fees, "gain_if_target_eur": shares * (target - price) * eur_per_unit - fees,
        "weight_after": (held_eur + invest) / total if total else 0.0,
        "binding": name, "binding_why": why,
        "caps": [{"name": n, "amount_eur": max(a, 0.0), "why": w, "binding": n == name} for n, a, w in caps],
        "exit_rules": [
            f"Stop inicial en {num(sl['stop'], 2)} {ccy} (−{pct(sl['stop_pct'], 1)}): {sl['method']}.",
            f"Objetivo en {num(target, 2)} {ccy} (+{pct(target / price - 1, 1)}): {num(h['target_r'], 1)} veces lo arriesgado. "
            "Al alcanzarlo, valora vender la mitad y subir el stop del resto al precio de entrada.",
            f"Stop dinámico: máximo desde la compra menos {num(h['atr_mult'], 1)} veces el rango medio diario; solo sube, nunca baja.",
            (f"Tiempo: si a los {h['timeout_days']} días no ha avanzado, cierra y libera el dinero para otra idea."
             if h["timeout_days"] else "Sin límite de tiempo: revisa la tesis en cada presentación de resultados."),
            "Tesis: si desaparece el motivo por el que compraste, se sale aunque no haya tocado el stop.",
        ],
        "notes": notes,
    }


def _core_plan(ticker: str, ctx: dict, px: tuple) -> dict:
    price, ccy, eur_per_unit = px
    total = ctx["state"]["summary"]["total_eur"] or 0.0
    cash = ctx["state"]["summary"]["cash_eur"] or 0.0
    lim = ctx["limits"]
    plan = coresat.core_plan(ctx["profile"], total, ctx["coresat"]["policy"])
    line = next((l for l in plan["lines"] if (l["vehicle"].get("ticker") or "").upper() == ticker), None)
    held_eur = (ctx["held"] or {}).get("market_value_eur") or 0.0
    cap_pos = lim["max_etf_position_pct"] * total - held_eur
    pending = sum(o["est_total_eur"] + o["est_fees_eur"] for o in db.q(
        "SELECT est_total_eur, est_fees_eur FROM orders WHERE side='buy' AND status IN ('pendiente','aprobada_manual','enviada')"))
    caps = [("tope por fondo", cap_pos, f"{pct(lim['max_etf_position_pct'], 0)} del patrimonio por ETF o fondo"),
            ("efectivo disponible", cash - pending - lim["min_cash_eur"], "efectivo menos compras pendientes y efectivo mínimo"),
            ("límite por orden", lim["max_order_eur"], "importe máximo por operación fijado en Riesgos")]
    if line:
        caps.insert(0, ("peso objetivo en el núcleo", line["amount_min_eur"] - held_eur,
                        f"{pct(line['weight_min_total'], 0)} del patrimonio en {line['class_name']} según la cartera {plan['model_label'].lower()}"))
    name, amount, why = min(caps, key=lambda c: c[1])
    amount = max(amount, 0.0)
    price_eur = price * eur_per_unit
    shares = math.floor(amount / price_eur + 1e-9) if price_eur > 0 else 0
    invest = shares * price_eur
    monthly = float(ctx["profile"].get("monthly_eur") or 0) * (line["weight_in_core"] if line else 0)
    return {
        "kind": "nucleo", "horizon": "largo", "label": "Núcleo de largo plazo", "currency": ccy, "entry": price,
        "stop": None, "target": None, "shares": shares, "amount_eur": invest,
        "est_fees_eur": orders.estimate_fees(invest, finance.norm_ccy(ccy, 1.0)[0]) if shares else 0.0,
        "weight_after": (held_eur + invest) / total if total else 0.0, "binding": name, "binding_why": why,
        "caps": [{"name": n, "amount_eur": max(a, 0.0), "why": w, "binding": n == name} for n, a, w in caps],
        "in_model": bool(line), "model": plan["model_label"], "monthly_eur": monthly,
        "exit_rules": [
            "Sin stop de precio: un ETF amplio no se vende por una caída del mercado; las caídas del 30-50 % forman parte del plan.",
            "Aportaciones periódicas" + (f" (unos {eur(monthly, 0)} al mes según tu perfil)" if monthly else "") + " en lugar de intentar acertar el momento.",
            "Se vende solo para rebalancear, si cambian tus objetivos o tu horizonte, o si el fondo cambia de índice o sube de coste.",
            "Antes de vender, revisa el coste fiscal: los ETF tributan al vender; los fondos indexados permiten traspaso sin tributar.",
        ],
        "notes": ([] if line else ["Este fondo no es uno de los vehículos de ejemplo de tu cartera modelo: comprueba qué índice replica y si se solapa con el núcleo que ya tienes."])
                 + (["Con los límites actuales no cabe ninguna participación: " + why + "."] if shares == 0 else []),
    }


def exit_check(ticker: str, ctx: dict, tech: dict, horizon: str) -> dict | None:
    """Revisión de una posición abierta frente a reglas de salida (no vende nada)."""
    held = ctx["held"]
    if not held or held.get("price") is None:
        return None
    ind = tech["indicators"]
    h = HORIZONS[horizon]
    q = db.q1("SELECT price, currency FROM quotes WHERE ticker=?", (ticker,))
    price = float(q["price"])
    avg = held["avg_price"] * finance.minor_unit_divisor(q["currency"] or ctx["inst"].get("currency"))   # en las unidades en que cotiza
    since = held.get("first_buy") or date.today().isoformat()
    closes = [c for d, c in technical.daily_closes(ticker) if d >= since]
    high = max(closes + [price]) if closes else price
    atr = ind.get("atr14") or 0.0
    trailing = high - h["atr_mult"] * atr if atr else None
    sl = stop_level(avg, ind, horizon)
    days = (date.today() - date.fromisoformat(since)).days
    pnl = price / avg - 1 if avg else None
    reasons, verdict = [], "mantener"

    def flag(level, text):
        nonlocal verdict
        reasons.append({"level": level, "text": text})
        order = {"mantener": 0, "revisar": 1, "valorar venta": 2}
        verdict = max(verdict, level, key=lambda v: order[v])

    if ctx["bucket"] == "nucleo":
        return {"verdict": "mantener", "horizon": "largo", "days_held": days, "pnl_pct": pnl, "high_since_buy": high,
                "reasons": [{"level": "mantener", "text": "Posición del núcleo: no se le aplican stops de precio. "
                             "Se revisa al rebalancear o si cambian tus objetivos."}], "trailing_stop": None, "initial_stop": None}
    if pnl is not None and pnl <= -sl["stop_pct"]:
        flag("valorar venta", f"Pierde un {pct(-pnl, 1)} desde tu precio medio: ha superado el stop inicial de referencia (−{pct(sl['stop_pct'], 1)}).")
    if trailing is not None and price < trailing and (pnl or 0) > 0:
        flag("revisar", f"Ha caído por debajo del stop dinámico ({num(trailing, 2)}): máximo desde la compra {num(high, 2)} menos "
                        f"{num(h['atr_mult'], 1)} veces el rango medio diario.")
    if pnl is not None and pnl >= h["target_r"] * sl["stop_pct"]:
        flag("revisar", f"Gana un {pct(pnl, 1)}: ha alcanzado el objetivo de {num(h['target_r'], 1)} veces el riesgo inicial. "
                        "Valora recoger parte y subir el stop del resto.")
    if h["timeout_days"] and days > h["timeout_days"] and (pnl or 0) < sl["stop_pct"]:
        flag("revisar", f"Lleva {days} días en cartera (el horizonte eran {h['timeout_days']}) sin avanzar lo suficiente: ¿sigue viva la tesis?")
    if horizon != "corto" and ind.get("sma200") and price < ind["sma200"]:
        flag("revisar", "Cotiza por debajo de su media de 200 sesiones: la tendencia de fondo se ha girado a la baja.")
    if not reasons:
        reasons.append({"level": "mantener", "text": "Ninguna regla de salida activada con los datos actuales."})
    return {"verdict": verdict, "horizon": horizon, "days_held": days, "pnl_pct": pnl, "high_since_buy": high,
            "trailing_stop": trailing, "initial_stop": sl["stop"], "reasons": reasons,
            "tax_note": "Antes de vender: la plusvalía tributa en el IRPF (FIFO) y, si vendes con pérdidas, no recompres en dos meses."}


def position_plan(ticker: str) -> dict:
    """Propuesta completa para la ficha: cuánto comprar, stop, objetivo y revisión de la posición si ya la tienes."""
    ticker = ticker.upper()
    ctx = _context(ticker)
    tech = technical.analyze(ticker)
    base = {"ticker": ticker, "bucket": ctx["bucket"], "tolerance": ctx["tolerance"], "profile_set": bool(ctx["profile"]),
            "total_eur": ctx["state"]["summary"]["total_eur"], "cash_eur": ctx["state"]["summary"]["cash_eur"],
            "coresat": {k: ctx["coresat"][k] for k in ("core_pct", "satellite_pct", "cash_pct", "satellite_room_eur", "policy")},
            "disclaimer": DISCLAIMER}
    if not tech.get("available"):
        return {**base, "available": False, "reason": tech.get("reason")}
    px = _price_eur(ticker, ctx["inst"])
    if not px:
        return {**base, "available": False, "reason": "Sin cotización o sin tipo de cambio: sincroniza los datos del activo."}
    if not (ctx["state"]["summary"]["total_eur"] or 0) > 0:
        return {**base, "available": False,
                "reason": "Registra primero tu presupuesto en «Mi portafolio»: el tamaño de la posición se calcula sobre tu patrimonio."}
    if ctx["bucket"] == "nucleo":
        plans = {"largo": _core_plan(ticker, ctx, px)}
    else:
        plans = {h: _satellite_plan(ticker, h, ctx, tech, px) for h in HORIZONS}
    return {**base, "available": True, "plans": plans, "held": bool(ctx["held"]),
            "exit": {h: exit_check(ticker, ctx, tech, h) for h in (["largo"] if ctx["bucket"] == "nucleo" else list(HORIZONS))}
                    if ctx["held"] else None,
            "method": ("Riesgo fijo por operación según tu tolerancia, stop por volatilidad o estructura y recorte por los límites "
                       "de la cartera. Los precios de stop y objetivo están en la divisa de cotización.")}
