"""Importación de movimientos en CSV (formato genérico, cabeceras en español o inglés).

Columnas: fecha, tipo, ticker, cantidad, precio, divisa, cambio_eur, comisiones_eur, importe_eur, id_externo, nota
tipo: compra|venta|aportacion|retirada|dividendo|interes|comision|impuesto|ajuste (o buy/sell/deposit/...)
cambio_eur: EUR por 1 unidad de la divisa en la fecha (1 si EUR). Si falta, se usa el tipo del BCE de ese día.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime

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


_AMBIGUO = re.compile(r"^-?[1-9]\d{0,2}\.\d{3}$")   # «1.000»: ¿mil o uno con tres decimales?
_MILES_PUNTO = re.compile(r"^-?\d{1,3}(\.\d{3}){2,}$")  # «1.000.000»: solo puede ser separador de miles
_MILES_COMA = re.compile(r"^-?\d{1,3}(,\d{3}){2,}$")


def _clean(s) -> str:
    return str(s).strip().replace("€", "").replace("\u00a0", "").replace(" ", "")


def number_style(values) -> str | None:
    """Deduce el formato numérico del fichero: «es» (1.234,56), «en» (1,234.56) o None si no hay pistas."""
    es = en = 0
    for v in values:
        if v is None:
            continue
        t = _clean(v)
        if not t or not re.fullmatch(r"-?[\d.,]+", t):
            continue
        if "," in t and "." in t:
            if t.rfind(",") > t.rfind("."):
                es += 1
            else:
                en += 1
        elif "," in t:
            if not _MILES_COMA.match(t):
                es += 1          # coma decimal (formato español; es también la opción por defecto)
        elif "." in t:
            if _MILES_PUNTO.match(t):
                es += 1
            elif not _AMBIGUO.match(t):
                en += 1          # punto decimal inequívoco (120.50, 0.125, 1.5)
    if es and not en:
        return "es"
    if en and not es:
        return "en"
    return None


def _num(s: str | None, style: str | None = None) -> float | None:
    """Convierte un número de un CSV. Si «1.000» es ambiguo y el fichero no da pistas, lo rechaza en vez de adivinar."""
    if s is None or str(s).strip() == "":
        return None
    t = _clean(s)
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", "") if (style == "en" or _MILES_COMA.match(t)) else t.replace(",", ".")
    elif "." in t:
        if _MILES_PUNTO.match(t) or (style == "es" and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t)):
            t = t.replace(".", "")
        elif style is None and _AMBIGUO.match(t):
            raise ValueError(f"número ambiguo '{s}': escribe {t.replace('.', '')} (miles) o {t.replace('.', ',')} (decimales)")
    return float(t)


def _date(s: str) -> str:
    s = s.strip()
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%y", "%Y-%m-%dT%H:%M:%S"):
        try:
            d = datetime.strptime(s[:19], f).date()
        except ValueError:
            continue
        if d > date.today():
            raise ValueError(f"fecha futura: {s}")
        if d.year < 1990:
            raise ValueError(f"fecha demasiado antigua: {s}")
        return d.isoformat()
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
    seen: dict[str, int] = {}
    records = list(rd)
    numeric = [cols[c] for c in ("quantity", "price", "fx_to_eur", "fees_eur", "amount_eur") if c in cols]
    style = number_style(r.get(h) for r in records for h in numeric)
    _n = lambda v: _num(v, style)
    for i, r in enumerate(records, start=2):
        try:
            g = lambda c: (r.get(cols[c]) if c in cols else None)
            typ = TYPES.get((g("type") or "").strip().lower())
            if not typ:
                raise ValueError(f"tipo desconocido '{g('type')}'")
            row = {"date": _date(g("date") or ""), "type": typ, "ticker": (g("ticker") or "").strip().upper() or None,
                   "name": (g("name") or "").strip() or None, "quantity": _n(g("quantity")), "price": _n(g("price")),
                   "currency": (g("currency") or "EUR").strip() or "EUR", "fx_to_eur": _n(g("fx_to_eur")),
                   "fees_eur": _n(g("fees_eur")) or 0.0, "amount_eur": _n(g("amount_eur")),
                   "external_id": (g("external_id") or "").strip() or None, "note": (g("note") or "").strip() or None}
            if typ in ("buy", "sell"):
                if not row["ticker"] or not row["quantity"] or row["price"] is None:
                    raise ValueError("compra/venta requiere ticker, cantidad y precio")
                if row["quantity"] <= 0:
                    raise ValueError("cantidad debe ser positiva")
                if row["price"] < 0 or row["fees_eur"] < 0 or (row["fx_to_eur"] is not None and row["fx_to_eur"] <= 0):
                    raise ValueError("precio, comisiones y cambio_eur no pueden ser negativos (cambio_eur > 0)")
            elif row["amount_eur"] is None:
                raise ValueError("el movimiento de efectivo requiere importe_eur")
            if not row["external_id"]:
                key = "|".join(str(row[k]) for k in ("date", "type", "ticker", "quantity", "price", "amount_eur", "fees_eur"))
                seen[key] = seen.get(key, 0) + 1
                if seen[key] > 1:   # dos operaciones idénticas el mismo día son dos operaciones, no un duplicado
                    key += f"|#{seen[key]}"
                row["external_id"] = "csv:" + hashlib.sha256(key.encode()).hexdigest()[:24]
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
