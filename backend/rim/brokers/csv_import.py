"""Importación de movimientos en CSV (formato genérico, cabeceras en español o inglés).

Columnas: fecha, tipo, ticker, cantidad, precio, divisa, cambio_eur, comisiones_eur, importe_eur, id_externo, nota
tipo: compra|venta|aportacion|retirada|dividendo|interes|comision|impuesto|ajuste (o buy/sell/deposit/...)
cambio_eur: EUR por 1 unidad de la divisa en la fecha (1 si EUR). Si falta, se usa el tipo del BCE de ese día.
"""
from __future__ import annotations

import csv
import hashlib
import io
from datetime import datetime

from .. import db
from ..data import fx

ALIASES = {
    "date": ["fecha", "date"], "type": ["tipo", "type", "operacion", "operación"], "ticker": ["ticker", "simbolo", "símbolo", "symbol"],
    "quantity": ["cantidad", "quantity", "acciones", "titulos", "títulos", "shares"], "price": ["precio", "price"],
    "currency": ["divisa", "currency", "moneda"], "fx_to_eur": ["cambio_eur", "fx_to_eur", "tipo_cambio"],
    "fees_eur": ["comisiones_eur", "comision_eur", "fees_eur", "fees", "comisiones"],
    "amount_eur": ["importe_eur", "amount_eur", "importe", "amount"], "external_id": ["id_externo", "external_id", "id"],
    "note": ["nota", "note", "descripcion", "descripción"], "name": ["nombre", "name"],
}
TYPES = {"compra": "buy", "buy": "buy", "venta": "sell", "sell": "sell", "aportacion": "deposit", "aportación": "deposit",
         "deposito": "deposit", "depósito": "deposit", "deposit": "deposit", "ingreso": "deposit", "retirada": "withdrawal",
         "withdrawal": "withdrawal", "dividendo": "dividend", "dividend": "dividend", "interes": "interest",
         "interés": "interest", "interest": "interest", "comision": "fee", "comisión": "fee", "fee": "fee",
         "impuesto": "tax", "retencion": "tax", "retención": "tax", "tax": "tax", "ajuste": "adjustment", "adjustment": "adjustment"}

TEMPLATE = ("fecha,tipo,ticker,nombre,cantidad,precio,divisa,cambio_eur,comisiones_eur,importe_eur,id_externo,nota\n"
            "2026-01-02,aportacion,,,,,,,,1000,,Aportación inicial\n"
            "2026-01-05,compra,VWCE,Vanguard FTSE All-World,5,120.50,EUR,1,1.00,,,\n")


def _num(s: str | None) -> float | None:
    if s is None or str(s).strip() == "":
        return None
    t = str(s).strip().replace("€", "").replace(" ", "")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    return float(t)


def _date(s: str) -> str:
    s = s.strip()
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:19], f).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Fecha no reconocida: {s}")


def parse(text: str) -> tuple[list[dict], list[str]]:
    sample = text[:4096]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rd = csv.DictReader(io.StringIO(text), delimiter=delim)
    cols = {}
    for h in rd.fieldnames or []:
        k = h.strip().lower()
        for canon, al in ALIASES.items():
            if k in al:
                cols[canon] = h
    rows, errors = [], []
    for i, r in enumerate(rd, start=2):
        try:
            g = lambda c: (r.get(cols[c]) if c in cols else None)
            typ = TYPES.get((g("type") or "").strip().lower())
            if not typ:
                raise ValueError(f"tipo desconocido '{g('type')}'")
            row = {"date": _date(g("date") or ""), "type": typ, "ticker": (g("ticker") or "").strip().upper() or None,
                   "name": (g("name") or "").strip() or None, "quantity": _num(g("quantity")), "price": _num(g("price")),
                   "currency": (g("currency") or "EUR").strip() or "EUR", "fx_to_eur": _num(g("fx_to_eur")),
                   "fees_eur": _num(g("fees_eur")) or 0.0, "amount_eur": _num(g("amount_eur")),
                   "external_id": (g("external_id") or "").strip() or None, "note": (g("note") or "").strip() or None}
            if typ in ("buy", "sell"):
                if not row["ticker"] or not row["quantity"] or row["price"] is None:
                    raise ValueError("compra/venta requiere ticker, cantidad y precio")
                if row["quantity"] <= 0:
                    raise ValueError("cantidad debe ser positiva")
            elif row["amount_eur"] is None:
                raise ValueError("el movimiento de efectivo requiere importe_eur")
            if not row["external_id"]:
                row["external_id"] = "csv:" + hashlib.sha256("|".join(str(row[k]) for k in
                    ("date", "type", "ticker", "quantity", "price", "amount_eur", "fees_eur")).encode()).hexdigest()[:24]
            rows.append(row)
        except Exception as e:
            errors.append(f"Línea {i}: {e}")
    return rows, errors


def import_rows(rows: list[dict], source: str = "csv") -> dict:
    added = dup = 0
    warnings = []
    for r in rows:
        if r["type"] in ("buy", "sell"):
            if r["ticker"] and not db.q1("SELECT 1 FROM instruments WHERE ticker=?", (r["ticker"],)):
                db.run("INSERT INTO instruments(ticker,name,currency) VALUES(?,?,?)", (r["ticker"], r["name"], r["currency"]))
            fxr = r["fx_to_eur"]
            ccy = "GBP" if r["currency"] in ("GBp", "GBX") else r["currency"].upper()
            if fxr is None:
                if ccy == "EUR":
                    fxr = 1.0
                else:
                    per = fx.rate_on(ccy, r["date"])
                    if not per:
                        warnings.append(f"{r['date']} {r['ticker']}: sin tipo de cambio {ccy} del BCE; se omite (añade cambio_eur).")
                        continue
                    fxr = 1 / per
            cur = db.run("""INSERT OR IGNORE INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur,source,external_id,note)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                         (r["date"], r["ticker"], r["type"], r["quantity"], r["price"], r["currency"], fxr, r["fees_eur"],
                          source, r["external_id"], r["note"]))
        else:
            cur = db.run("""INSERT OR IGNORE INTO cash_movements(date,type,amount_eur,ticker,source,external_id,note)
                            VALUES(?,?,?,?,?,?,?)""",
                         (r["date"], r["type"], r["amount_eur"], r["ticker"], source, r["external_id"], r["note"]))
        if cur:
            added += 1
        else:
            dup += 1
    return {"added": added, "duplicates": dup, "warnings": warnings}
