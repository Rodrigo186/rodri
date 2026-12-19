"""Agente operativo: preparación, validación, aprobación y registro de órdenes.

Principios:
- Ninguna orden se ejecuta sin aprobación expresa del titular (contraseña + frase de confirmación).
- Solo contado: sin apalancamiento, sin derivados, sin ventas en corto.
- Se bloquean duplicados, importes superiores al efectivo y órdenes con modo lectura o parada activos.
- Con el adaptador manual, la orden aprobada debe ejecutarse a mano en el bróker; la plataforma nunca
  afirma que se ha ejecutado hasta que se registra la ejecución real.
"""
from __future__ import annotations

from .fmt import eur, num, pct

import hashlib
import json
from datetime import date, datetime, timedelta, timezone

from . import audit, db, finance, risk, state
from .brokers import get_broker
from .data import fx

DEFAULT_FEES = {"fixed_eur": 1.0, "pct": 0.0, "min_eur": 0.0, "fx_pct": 0.0025,
                "note": "Modelo de comisiones estimado. Ajústalo en Ajustes con las tarifas reales de tu bróker."}
PRICE_DRIFT_MAX = 0.05
APPROVAL_TTL_HOURS = 72

STATUS_LABELS = {
    "pendiente": "Pendiente de autorización", "aprobada_manual": "Aprobada · ejecútala en tu bróker",
    "enviada": "Enviada al bróker", "ejecutada": "Ejecutada (registrada)", "rechazada": "Rechazada",
    "cancelada": "Cancelada", "caducada": "Caducada",
}


class OrderError(Exception):
    pass


def fee_model() -> dict:
    return {**DEFAULT_FEES, **db.get_setting("fee_model", {})}


def estimate_fees(gross_eur: float, currency: str) -> float:
    m = fee_model()
    f = m["fixed_eur"] + gross_eur * m["pct"]
    if currency != "EUR":
        f += gross_eur * m["fx_pct"]
    return round(max(f, m["min_eur"]), 2)


def guard(action: str = "operar") -> None:
    if db.get_setting("kill_switch", False):
        raise OrderError("Parada de emergencia activa: todas las operaciones están bloqueadas.")
    if db.get_setting("read_only", False) and action != "leer":
        raise OrderError("Modo solo lectura activo: no se pueden preparar ni aprobar operaciones.")


def _checks(ticker: str, side: str, qty: float, price: float, ccy: str, exclude_id: int | None = None) -> dict:
    lim = risk.limits()
    st = state.current()
    summ, pos = st["summary"], st["positions"]
    inst = db.q1("SELECT * FROM instruments WHERE ticker=?", (ticker,)) or {}
    rates = fx.latest()
    nccy, nprice = finance.norm_ccy(ccy, price)
    per = rates.get(nccy)
    if not per:
        raise OrderError(f"No hay tipo de cambio para {nccy}; sincroniza los datos antes de operar.")
    gross = qty * nprice / per
    fees = estimate_fees(gross, nccy)
    errors, warnings = [], []
    if qty <= 0 or price <= 0:
        errors.append("Cantidad y precio deben ser positivos.")
    if (inst.get("type") or "stock") not in lim["allowed_types"]:
        errors.append(f"Tipo de activo no permitido ({inst.get('type')}). Solo acciones, ETF y fondos al contado.")
    held = next((p for p in pos if p["ticker"] == ticker), None)
    cash = summ["cash_eur"]
    pending_buys = sum(o["est_total_eur"] + o["est_fees_eur"] for o in db.q(
        "SELECT * FROM orders WHERE side='buy' AND status IN ('pendiente','aprobada_manual','enviada') AND id IS NOT ?", (exclude_id,)))
    if side == "buy":
        cash_after = cash - gross - fees
        if gross + fees > cash - pending_buys + 1e-6:
            errors.append(f"Importe ({eur(gross + fees, 2)}) superior al efectivo disponible "
                          f"({eur(cash - pending_buys, 2)} tras otras compras pendientes). Sin apalancamiento.")
        if cash_after - pending_buys < lim["min_cash_eur"]:
            errors.append(f"El efectivo restante ({eur(cash_after - pending_buys, 2)}, contando otras compras pendientes) "
                          "quedaría por debajo del mínimo configurado.")
    else:
        cash_after = cash + gross - fees
        pending_sells = sum(o["quantity"] for o in db.q(
            "SELECT quantity FROM orders WHERE ticker=? AND side='sell' AND status IN ('pendiente','aprobada_manual','enviada') AND id IS NOT ?",
            (ticker, exclude_id)))
        if not held or qty > held["quantity"] - pending_sells + 1e-9:
            errors.append(f"No tienes suficientes acciones de {ticker} (en cartera: {held['quantity'] if held else 0:g}, "
                          f"ya comprometidas en ventas pendientes: {pending_sells:g}). Sin ventas en corto.")
    if gross > lim["max_order_eur"]:
        errors.append(f"La orden ({eur(gross, 2)}) supera el límite por operación ({eur(lim['max_order_eur'], 0)}).")
    today = datetime.now(timezone.utc).date().isoformat()  # created_at se guarda en UTC
    day_total = sum(o["est_total_eur"] for o in db.q(
        "SELECT est_total_eur FROM orders WHERE substr(created_at,1,10)=? AND status NOT IN ('rechazada','cancelada','caducada') AND id IS NOT ?",
        (today, exclude_id)))
    if day_total + gross > lim["max_daily_orders_eur"]:
        errors.append(f"Se superaría el límite diario de órdenes ({eur(lim['max_daily_orders_eur'], 0)}).")
    # distribución resultante
    total = summ["total_eur"] - fees
    alloc = {p["ticker"]: (p["market_value_eur"] or 0) for p in pos}
    alloc[ticker] = alloc.get(ticker, 0) + (gross if side == "buy" else -gross)
    alloc["Efectivo"] = cash_after
    alloc_after = sorted(({"label": k, "value_eur": v, "weight": v / total if total else 0} for k, v in alloc.items() if v > 0.005),
                         key=lambda x: -x["value_eur"])
    if side == "buy":
        w = alloc[ticker] / total if total else 0
        cap = lim["max_etf_position_pct"] if inst.get("type") in ("etf", "fund") else lim["max_position_pct"]
        if w > cap + 1e-9:
            errors.append(f"Tras la compra {ticker} pesaría {pct(w, 1)} del patrimonio (límite {pct(cap, 0)}). "
                          "Reduce la cantidad o cambia el límite en Riesgos.")
        sector = inst.get("sector") or "Sin clasificar"
        if (inst.get("type") or "stock") == "stock" and sector == "Sin clasificar":
            warnings.append(f"{ticker} no tiene sector asignado: no se puede comprobar el límite por sector.")
        elif (inst.get("type") or "stock") == "stock" and sector != "Diversificado":
            # sobre el patrimonio total (como el límite por posición), para no bloquear las primeras compras
            in_sector = sum(p["market_value_eur"] or 0 for p in pos if p.get("sector") == sector and p["ticker"] != ticker) + alloc[ticker]
            ws = in_sector / total if total else 0
            if ws > lim["max_sector_pct"] + 1e-9:
                errors.append(f"Tras la compra el sector {sector} supondría el {pct(ws, 1)} del patrimonio "
                              f"(límite {pct(lim['max_sector_pct'], 0)}).")
    q = db.q1("SELECT ts, check_diff_pct FROM quotes WHERE ticker=?", (ticker,))
    if q and q["check_diff_pct"] and q["check_diff_pct"] > 0.02:
        warnings.append(f"La cotización de {ticker} difiere un {pct(q['check_diff_pct'], 1)} entre fuentes: verifica el precio en tu bróker.")
    if not q:
        warnings.append("No hay cotización registrada: el precio límite lo has introducido tú.")
    return {"gross_eur": gross, "fees_eur": fees, "cash_after_eur": cash_after, "alloc_after": alloc_after,
            "errors": errors, "warnings": warnings, "fx_per_eur": per, "currency_norm": nccy, "price_norm": nprice}


def preview(ticker: str, side: str, quantity: float, limit_price: float | None = None) -> dict:
    ticker = ticker.upper().strip()
    if side not in ("buy", "sell"):
        raise OrderError("Tipo de operación no válido.")
    q = db.q1("SELECT price, currency FROM quotes WHERE ticker=?", (ticker,))
    inst = db.q1("SELECT * FROM instruments WHERE ticker=?", (ticker,))
    if not inst:
        raise OrderError(f"{ticker} no está dado de alta. Añádelo primero (Cartera o Oportunidades).")
    price = limit_price or (q and q["price"])
    if not price:
        raise OrderError("Sin precio: indica un precio límite o sincroniza la cotización.")
    ccy = (q and q["currency"]) or inst.get("currency") or "EUR"
    c = _checks(ticker, side, float(quantity), float(price), ccy)
    return {"ticker": ticker, "name": inst.get("name"), "side": side, "quantity": float(quantity), "limit_price": float(price),
            "currency": ccy, **c}


def create(ticker: str, side: str, quantity: float, limit_price: float | None, rationale: str, risks: str,
           origin: str = "usuario", actor: str = "titular") -> dict:
    guard()
    p = preview(ticker, side, quantity, limit_price)
    if p["errors"]:
        raise OrderError(" ".join(p["errors"]))
    dup = db.q1("SELECT id FROM orders WHERE ticker=? AND side=? AND status IN ('pendiente','aprobada_manual','enviada')",
                (p["ticker"], side))
    if dup:
        raise OrderError(f"Ya existe una orden activa de {('compra' if side == 'buy' else 'venta')} de {p['ticker']} "
                         f"(#{dup['id']}). Resuélvela antes de crear otra (protección contra duplicados).")
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    idem = hashlib.sha256(f"{p['ticker']}|{side}|{p['quantity']:.6f}|{p['limit_price']:.4f}|{now[:16]}".encode()).hexdigest()
    oid = db.run("""INSERT INTO orders(created_at,ticker,side,quantity,limit_price,currency,fx_to_eur,est_total_eur,est_fees_eur,
                    rationale,risks,cash_after_eur,allocation_after,status,origin,idem_key,checks,broker)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                 (now, p["ticker"], side, p["quantity"], p["limit_price"], p["currency"], 1 / p["fx_per_eur"], p["gross_eur"],
                  p["fees_eur"], rationale or "", risks or "", p["cash_after_eur"], json.dumps(p["alloc_after"]), "pendiente",
                  origin, idem, json.dumps({"warnings": p["warnings"]}), get_broker().name))
    if not oid:
        raise OrderError("Orden duplicada (misma clave de idempotencia).")
    audit.record(actor, "orden.preparada", {"id": oid, "ticker": p["ticker"], "side": side, "qty": p["quantity"],
                                            "price": p["limit_price"], "origin": origin})
    _alert_pending(oid, p)
    return get(oid)


def _alert_pending(oid, p):
    db.run("INSERT OR IGNORE INTO alerts(created_at,level,kind,message,ticker,dedup) VALUES(?,?,?,?,?,?)",
           (audit.now_iso(), "media", "orden", f"Orden #{oid} de {'compra' if p['side'] == 'buy' else 'venta'} de "
            f"{p['quantity']:g} {p['ticker']} pendiente de tu autorización.", p["ticker"], f"orden-{oid}"))


def get(oid: int) -> dict:
    o = db.q1("SELECT * FROM orders WHERE id=?", (oid,))
    if not o:
        raise OrderError("Orden no encontrada.")
    o["allocation_after"] = json.loads(o["allocation_after"] or "[]")
    o["checks"] = json.loads(o["checks"] or "{}")
    o["status_label"] = STATUS_LABELS.get(o["status"], o["status"])
    o["confirm_phrase"] = f"APROBAR {o['id']}"
    return o


def list_orders(status: str | None = None) -> list[dict]:
    expire_old()
    rows = db.q("SELECT id FROM orders " + ("WHERE status=? " if status else "") + "ORDER BY id DESC LIMIT 200",
                (status,) if status else ())
    return [get(r["id"]) for r in rows]


def expire_old() -> None:
    cut = (datetime.now(timezone.utc) - timedelta(hours=APPROVAL_TTL_HOURS)).replace(microsecond=0).isoformat()
    for o in db.q("SELECT id FROM orders WHERE status='pendiente' AND created_at < ?", (cut,)):
        db.run("UPDATE orders SET status='caducada', decided_at=? WHERE id=?", (audit.now_iso(), o["id"]))
        audit.record("sistema", "orden.caducada", {"id": o["id"]})


def approve(oid: int, password_ok: bool, phrase: str, actor: str = "titular") -> dict:
    guard()
    o = get(oid)
    if o["status"] != "pendiente":
        raise OrderError(f"La orden #{oid} no está pendiente (estado: {o['status_label']}).")
    if not password_ok:
        audit.record(actor, "orden.aprobacion_fallida", {"id": oid, "motivo": "contraseña"})
        raise OrderError("Contraseña incorrecta. La orden no se ha aprobado.")
    if (phrase or "").strip().upper() != o["confirm_phrase"]:
        raise OrderError(f"Escribe exactamente «{o['confirm_phrase']}» para confirmar.")
    c = _checks(o["ticker"], o["side"], o["quantity"], o["limit_price"], o["currency"], exclude_id=oid)
    if c["errors"]:
        raise OrderError("La orden ya no supera las comprobaciones: " + " ".join(c["errors"]))
    q = db.q1("SELECT price FROM quotes WHERE ticker=?", (o["ticker"],))
    if q and abs(q["price"] / o["limit_price"] - 1) > PRICE_DRIFT_MAX:
        raise OrderError(f"El precio actual ({q['price']:.2f}) se aleja más de un {pct(PRICE_DRIFT_MAX, 0)} del preparado "
                         f"({o['limit_price']:.2f}). Cancela y prepara la orden de nuevo.")
    broker = get_broker()
    now = audit.now_iso()
    if broker.capabilities.get("place_orders"):
        res = broker.submit_order(o)
        db.run("UPDATE orders SET status='enviada', approved_at=?, decided_at=?, broker_ref=? WHERE id=?",
               (now, now, res.get("ref"), oid))
        audit.record(actor, "orden.aprobada_enviada", {"id": oid, "broker": broker.name, "ref": res.get("ref")})
    else:
        db.run("UPDATE orders SET status='aprobada_manual', approved_at=?, decided_at=? WHERE id=?", (now, now, oid))
        audit.record(actor, "orden.aprobada_manual", {"id": oid, "broker": broker.name})
    db.run("UPDATE alerts SET read=1 WHERE dedup=?", (f"orden-{oid}",))
    return get(oid)


def reject(oid: int, reason: str = "", actor: str = "titular") -> dict:
    o = get(oid)
    if o["status"] not in ("pendiente", "aprobada_manual"):
        raise OrderError("Solo se pueden rechazar o cancelar órdenes pendientes o aprobadas sin ejecutar.")
    new = "rechazada" if o["status"] == "pendiente" else "cancelada"
    db.run("UPDATE orders SET status=?, decided_at=?, note=? WHERE id=?", (new, audit.now_iso(), reason[:500], oid))
    db.run("UPDATE alerts SET read=1 WHERE dedup=?", (f"orden-{oid}",))
    audit.record(actor, f"orden.{new}", {"id": oid, "motivo": reason[:200]})
    return get(oid)


def register_fill(oid: int, fill_price: float, fill_quantity: float, fees_eur: float, fill_date: str | None,
                  fx_to_eur: float | None = None, broker_ref: str = "", actor: str = "titular") -> dict:
    """Registra la ejecución REAL comunicada por tu bróker (precio/cantidad de la confirmación)."""
    if db.get_setting("kill_switch", False):
        raise OrderError("Parada de emergencia activa.")
    o = get(oid)
    if o["status"] not in ("aprobada_manual", "enviada"):
        raise OrderError("Solo se registran ejecuciones de órdenes aprobadas.")
    if fill_quantity <= 0 or fill_quantity > o["quantity"] + 1e-9 or fill_price <= 0:
        raise OrderError("Cantidad o precio de ejecución no válidos (no puede superar la cantidad aprobada).")
    if fees_eur < 0 or (fx_to_eur is not None and fx_to_eur <= 0):
        raise OrderError("Las comisiones no pueden ser negativas y el tipo de cambio debe ser positivo.")
    try:
        d = finance.valid_date(fill_date) if fill_date else date.today().isoformat()
    except ValueError as e:
        raise OrderError(str(e))
    fxr = fx_to_eur
    if fxr is None:
        ccy = finance.norm_ccy(o["currency"], 0)[0]
        per = fx.rate_on(ccy, d) if ccy != "EUR" else 1.0
        fxr = 1 / per if per else o["fx_to_eur"]
    with db.tx() as c:
        c.execute("""INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur,source,external_id,note,order_id)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (d, o["ticker"], o["side"], fill_quantity, fill_price, o["currency"], fxr, fees_eur, "orden",
                   f"order:{oid}", f"Ejecución registrada de la orden #{oid}", oid))
        c.execute("""UPDATE orders SET status='ejecutada', executed_at=?, fill_price=?, fill_quantity=?, broker_ref=? WHERE id=?""",
                  (audit.now_iso(), fill_price, fill_quantity, broker_ref[:100], oid))
    audit.record(actor, "orden.ejecucion_registrada", {"id": oid, "price": fill_price, "qty": fill_quantity, "fees": fees_eur})
    state.invalidate()
    return get(oid)
