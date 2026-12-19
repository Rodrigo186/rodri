"""Cálculos financieros puros (sin red). Coste por lotes FIFO, criterio fiscal español para valores homogéneos.

Convenciones:
- Importes de la cuenta en EUR. Precios de activos en su divisa.
- fx_to_eur de una transacción = EUR por 1 unidad de la divisa del activo en la fecha de la operación.
- Tabla fx_rates: per_eur = unidades de divisa por 1 EUR (formato BCE). EUR = importe / per_eur.
- 'GBp' (peniques) se convierte a GBP dividiendo entre 100.
"""
from __future__ import annotations

import bisect
import re
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Iterable

FLOW_IN = {"deposit"}
FLOW_OUT = {"withdrawal"}


def norm_ccy(ccy: str | None, amount: float) -> tuple[str, float]:
    c = (ccy or "EUR").strip()
    # Cotizaciones en fracciones de la divisa: peniques (GBp/GBX), céntimos sudafricanos (ZAc) y agorot (ILA)
    if c == "GBp" or c.upper() == "GBX":
        return "GBP", amount / 100.0
    if c == "ZAc" or c.upper() == "ZAC":
        return "ZAR", amount / 100.0
    if c.upper() == "ILA":
        return "ILS", amount / 100.0
    return c.upper(), amount


def minor_unit_divisor(ccy: str | None) -> float:
    """100 si la divisa cotiza en peniques o céntimos; 1 en el resto."""
    return 1.0 / norm_ccy(ccy, 1.0)[1]


@dataclass
class Lot:
    date: str
    qty: float
    cost_eur: float      # coste total del lote (incluye comisiones de compra)
    cost_ccy: float      # precio*cantidad en divisa del activo (sin comisiones)


@dataclass
class Realized:
    date: str
    ticker: str
    qty: float
    proceeds_eur: float
    cost_eur: float
    gain_eur: float
    buy_dates: list[str] = field(default_factory=list)


@dataclass
class Book:
    lots: dict[str, list[Lot]]
    realized: list[Realized]
    cash_eur: float
    contributed_eur: float
    deposits_eur: float
    withdrawals_eur: float
    dividends_eur: float
    interest_eur: float
    fees_eur: float
    taxes_eur: float
    warnings: list[str]


def adjust_for_splits(transactions: Iterable[dict], splits: Iterable[dict], today: str | None = None) -> tuple[list[dict], list[dict]]:
    """Expresa las operaciones anteriores a un split en acciones de hoy (cantidad × ratio, precio ÷ ratio).

    Un split con fecha D afecta a las operaciones con fecha anterior a D. El importe (cantidad × precio) no cambia,
    así que el efectivo y el coste no varían; las cantidades casan con la cotización actual y con los cierres
    históricos de Yahoo, que ya vienen ajustados por splits. Devuelve (operaciones, ajustes aplicados).
    """
    by_tk: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for s in splits:
        r = float(s.get("ratio") or 0)
        if r > 0 and abs(r - 1) > 1e-12 and (not today or s["date"][:10] <= today):
            by_tk[s["ticker"].upper()].append((s["date"][:10], r))
    out, applied = [], {}
    for t in transactions:
        f, hits = 1.0, []
        for d, r in by_tk.get((t["ticker"] or "").upper(), []):
            if t["date"][:10] < d:
                f *= r
                hits.append((d, r))
        if f != 1.0:
            t = {**t, "quantity": float(t["quantity"]) * f, "price": float(t["price"]) / f, "split_factor": f}
            for d, r in hits:
                applied[(t["ticker"].upper(), d)] = r
        out.append(t)
    return out, [{"ticker": k[0], "date": k[1], "ratio": v} for k, v in sorted(applied.items())]


def build_book(transactions: Iterable[dict], cash_movements: Iterable[dict], until: str | None = None) -> Book:
    """Reproduce el historial hasta 'until' (incluido) y devuelve lotes abiertos, realizados y efectivo."""
    events = []
    for t in transactions:
        if until and t["date"][:10] > until:
            continue
        events.append((t["date"][:10], 1, t.get("id") or 0, "tx", t))
    for m in cash_movements:
        if until and m["date"][:10] > until:
            continue
        events.append((m["date"][:10], 0, m.get("id") or 0, "cash", m))
    events.sort(key=lambda e: (e[0], e[1], e[2]))

    lots: dict[str, list[Lot]] = defaultdict(list)
    realized: list[Realized] = []
    cash = contributed = deposits = withdrawals = divs = interest = fees = taxes = 0.0
    warnings: list[str] = []
    for d, _, _, kind, e in events:
        if kind == "cash":
            a = float(e["amount_eur"])
            typ = e["type"]
            if typ == "deposit":
                cash += abs(a); contributed += abs(a); deposits += abs(a)
            elif typ == "withdrawal":
                cash -= abs(a); contributed -= abs(a); withdrawals += abs(a)
            elif typ == "dividend":
                cash += a; divs += a
            elif typ == "interest":
                cash += a; interest += a
            elif typ == "fee":
                cash -= abs(a); fees += abs(a)
            elif typ == "tax":
                cash -= abs(a); taxes += abs(a)
            else:  # adjustment
                cash += a
            continue
        tk = e["ticker"].upper()
        ccy, price = norm_ccy(e.get("currency"), float(e["price"]))
        qty = float(e["quantity"])
        fx = float(e.get("fx_to_eur") or 1.0)
        fee = float(e.get("fees_eur") or 0.0)
        gross_eur = qty * price * fx
        fees += fee
        if e["side"] == "buy":
            cash -= gross_eur + fee
            lots[tk].append(Lot(d, qty, gross_eur + fee, qty * price))
        else:
            held = sum(l.qty for l in lots[tk])
            if qty > held + 1e-9:
                warnings.append(f"Venta de {qty} {tk} el {d} supera las {held:g} acciones en cartera; se ignora el exceso.")
                qty_eff = held
            else:
                qty_eff = qty
            proceeds = qty_eff * price * fx - fee
            cash += proceeds
            remaining, cost, bdates = qty_eff, 0.0, []
            while remaining > 1e-12 and lots[tk]:
                lot = lots[tk][0]
                take = min(lot.qty, remaining)
                frac = take / lot.qty
                cost += lot.cost_eur * frac
                bdates.append(lot.date)
                lot.cost_eur -= lot.cost_eur * frac
                lot.cost_ccy -= lot.cost_ccy * frac
                lot.qty -= take
                remaining -= take
                if lot.qty <= 1e-12:
                    lots[tk].pop(0)
            realized.append(Realized(d, tk, qty_eff, proceeds, cost, proceeds - cost, bdates))
    return Book({k: v for k, v in lots.items() if v}, realized, cash, contributed, deposits, withdrawals,
                divs, interest, fees, taxes, warnings)


def positions(book: Book, quotes: dict[str, dict], per_eur: dict[str, float], instruments: dict[str, dict]) -> list[dict]:
    out = []
    for tk, ls in book.lots.items():
        qty = sum(l.qty for l in ls)
        if qty <= 1e-12:
            continue
        cost_eur = sum(l.cost_eur for l in ls)
        cost_ccy = sum(l.cost_ccy for l in ls)
        inst = instruments.get(tk, {})
        qte = quotes.get(tk)
        price = ccy = None
        mv = None
        day_chg = None
        if qte and qte.get("price") is not None:
            ccy, price = norm_ccy(qte.get("currency") or inst.get("currency"), float(qte["price"]))
            rate = per_eur.get(ccy, 1.0 if ccy == "EUR" else None)
            if rate:
                mv = qty * price / rate
                if qte.get("prev_close"):
                    _, pc = norm_ccy(qte.get("currency"), float(qte["prev_close"]))
                    day_chg = (price / pc - 1) if pc else None
        pnl = (mv - cost_eur) if mv is not None else None
        out.append({
            "ticker": tk, "name": inst.get("name") or tk, "type": inst.get("type") or "stock",
            "sector": inst.get("sector") or "Sin clasificar", "country": inst.get("country") or "Sin clasificar",
            "currency": ccy or norm_ccy(inst.get("currency"), 0)[0], "logo": inst.get("logo"),
            "quantity": qty, "avg_price": cost_ccy / qty, "avg_cost_eur": cost_eur / qty,
            "price": price, "cost_eur": cost_eur, "market_value_eur": mv, "pnl_eur": pnl,
            "pnl_pct": (pnl / cost_eur) if (pnl is not None and cost_eur) else None,
            "day_change_pct": day_chg, "first_buy": ls[0].date,
            "quote_ts": qte.get("ts") if qte else None, "quote_source": qte.get("source") if qte else None,
        })
    total = sum(p["market_value_eur"] or 0 for p in out)
    for p in out:
        p["weight"] = (p["market_value_eur"] / total) if (total and p["market_value_eur"] is not None) else None
    out.sort(key=lambda p: -(p["market_value_eur"] or 0))
    return out


def summary(book: Book, pos: list[dict]) -> dict:
    mv = sum(p["market_value_eur"] or 0 for p in pos)
    missing = [p["ticker"] for p in pos if p["market_value_eur"] is None]
    cost = sum(p["cost_eur"] for p in pos)
    total = mv + book.cash_eur
    realized = sum(r.gain_eur for r in book.realized)
    unreal = sum(p["pnl_eur"] or 0 for p in pos)
    total_pnl = total - book.contributed_eur
    return {
        "total_eur": total, "market_value_eur": mv, "cost_eur": cost, "cash_eur": book.cash_eur,
        "contributed_eur": book.contributed_eur, "deposits_eur": book.deposits_eur,
        "withdrawals_eur": book.withdrawals_eur, "unrealized_pnl_eur": unreal, "realized_pnl_eur": realized,
        "dividends_eur": book.dividends_eur, "interest_eur": book.interest_eur, "fees_eur": book.fees_eur,
        "taxes_eur": book.taxes_eur, "total_pnl_eur": total_pnl,
        # Sobre las aportaciones BRUTAS: con las netas, una retirada dispararía el porcentaje (o lo dejaría sin dato)
        "total_return_pct": (total_pnl / book.deposits_eur) if book.deposits_eur > 0 else None,
        "positions": len(pos), "missing_prices": missing, "warnings": book.warnings,
        "complete": not missing,
    }


def group_weights(pos: list[dict], key: str) -> list[dict]:
    agg: dict[str, float] = defaultdict(float)
    for p in pos:
        if p["market_value_eur"]:
            agg[p.get(key) or "Sin clasificar"] += p["market_value_eur"]
    total = sum(agg.values())
    return sorted(({"label": k, "value_eur": v, "weight": v / total if total else 0} for k, v in agg.items()),
                  key=lambda x: -x["value_eur"])


# ---------------------------------------------------------------- series temporales

class Series:
    """Serie de precios con búsqueda del último valor conocido (relleno hacia delante)."""

    def __init__(self, points: list[tuple[str, float]]):
        pts = sorted(points)
        self.dates = [p[0] for p in pts]
        self.vals = [p[1] for p in pts]

    def at(self, d: str) -> float | None:
        i = bisect.bisect_right(self.dates, d) - 1
        return self.vals[i] if i >= 0 else None


def valid_date(s, allow_future: bool = False) -> str:
    """Devuelve la fecha AAAA-MM-DD validada (día real del calendario y, salvo indicación, no futura)."""
    txt = str(s or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", txt):
        raise ValueError("La fecha debe tener el formato AAAA-MM-DD.")
    try:
        d = date.fromisoformat(txt)
    except ValueError:
        raise ValueError(f"La fecha {txt} no existe en el calendario.")
    if d.year < 1990:
        raise ValueError("La fecha es demasiado antigua (anterior a 1990).")
    if not allow_future and d > date.today():
        raise ValueError("La fecha no puede ser posterior a hoy.")
    return txt


def daterange(start: str, end: str) -> list[str]:
    d0, d1 = date.fromisoformat(start), date.fromisoformat(end)
    return [(d0 + timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]


def reconstruct_history(transactions: list[dict], cash_movements: list[dict], price_series: dict[str, Series],
                        fx_series: dict[str, Series], ccy_of: dict[str, str], end: str, step_days: int = 1) -> list[dict]:
    """Patrimonio diario reconstruido a partir de operaciones y cierres históricos."""
    # Los movimientos con fecha posterior a «end» (o con fecha imposible) no entran en el histórico
    def _ok(d: str) -> bool:
        try:
            return date.fromisoformat(d[:10]).isoformat() <= end
        except ValueError:
            return False
    transactions = [t for t in transactions if _ok(t["date"])]
    cash_movements = [m for m in cash_movements if _ok(m["date"])]
    all_dates = [t["date"][:10] for t in transactions] + [m["date"][:10] for m in cash_movements]
    if not all_dates:
        return []
    days = daterange(min(all_dates), end)[::step_days]
    if not days or days[-1] != end:
        days.append(end)
    txs = sorted(transactions, key=lambda t: (t["date"], t.get("id") or 0))
    cms = sorted(cash_movements, key=lambda m: (m["date"], m.get("id") or 0))
    out = []
    for d in days:
        book = build_book([t for t in txs if t["date"][:10] <= d], [m for m in cms if m["date"][:10] <= d])
        mv, cost, partial = 0.0, 0.0, False
        for tk, ls in book.lots.items():
            qty = sum(l.qty for l in ls)
            cost += sum(l.cost_eur for l in ls)
            s = price_series.get(tk)
            px = s.at(d) if s else None
            ccy, px2 = norm_ccy(ccy_of.get(tk, "EUR"), px) if px is not None else (None, None)
            if px2 is None:
                partial = True
                mv += sum(l.cost_eur for l in ls)  # sin precio: se usa el coste y se marca como parcial
                continue
            if ccy == "EUR":
                rate = 1.0
            else:
                fs = fx_series.get(ccy)
                rate = fs.at(d) if fs else None
            if not rate:
                partial = True
                mv += sum(l.cost_eur for l in ls)
                continue
            mv += qty * px2 / rate
        out.append({"date": d, "market_value_eur": mv, "cost_eur": cost, "cash_eur": book.cash_eur,
                     "contributed_eur": book.contributed_eur, "total_eur": mv + book.cash_eur, "partial": partial})
    return out


def external_flows(cash_movements: list[dict]) -> dict[str, float]:
    f: dict[str, float] = defaultdict(float)
    for m in cash_movements:
        if m["type"] == "deposit":
            f[m["date"][:10]] += abs(m["amount_eur"])
        elif m["type"] == "withdrawal":
            f[m["date"][:10]] -= abs(m["amount_eur"])
    return f


def twr(history: list[dict], flows: dict[str, float], start: str | None = None, end: str | None = None) -> float | None:
    """Rentabilidad ponderada por tiempo: elimina el efecto de aportaciones y retiradas.

    Las aportaciones netas se suponen al inicio del día (ya trabajan ese día) y las retiradas netas al final
    (el dinero retirado estuvo invertido ese día). Los flujos de fechas sin punto en el histórico se asignan al
    punto siguiente. Sin fecha de inicio, el primer día cuenta desde la aportación inicial.
    """
    h = [x for x in history if (not start or x["date"] >= start) and (not end or x["date"] <= end)]
    if len(h) < 2:
        return None
    fdates = sorted(flows)

    def flow(after: str, upto: str) -> float:
        i = bisect.bisect_right(fdates, after)
        tot = 0.0
        while i < len(fdates) and fdates[i] <= upto:
            tot += flows[fdates[i]]
            i += 1
        return tot

    g = 1.0
    if history and h[0]["date"] == history[0]["date"]:
        f0 = flow("", h[0]["date"])
        if f0 > 1e-9:
            g = h[0]["total_eur"] / f0   # primer día: comisiones y variación de las compras iniciales
    prev, prev_d = h[0]["total_eur"], h[0]["date"]
    for x in h[1:]:
        f = flow(prev_d, x["date"])
        if f >= 0:
            if prev + f > 1e-9:
                g *= x["total_eur"] / (prev + f)
        elif prev > 1e-9:
            g *= (x["total_eur"] - f) / prev
        prev, prev_d = x["total_eur"], x["date"]
    return g - 1


def xirr(cashflows: list[tuple[str, float]]) -> float | None:
    """TIR por fechas (rentabilidad ponderada por dinero). Aportaciones negativas, valor final positivo."""
    if len(cashflows) < 2 or not any(c < 0 for _, c in cashflows) or not any(c > 0 for _, c in cashflows):
        return None
    d0 = date.fromisoformat(min(d for d, _ in cashflows))
    ts = [((date.fromisoformat(d) - d0).days / 365.25, c) for d, c in cashflows]

    def npv(r):
        return sum(c / (1 + r) ** t for t, c in ts)

    lo, hi = -0.9999, 10.0
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def period_returns(history: list[dict], flows: dict[str, float], today: str) -> dict:
    if not history:
        return {}
    t = date.fromisoformat(today)
    def ago(days):
        return (t - timedelta(days=days)).isoformat()
    first = history[0]["date"]
    years = max((t - date.fromisoformat(first)).days / 365.25, 0)
    def w(start=None):
        """TWR de la ventana; None si algún punto usa coste en vez de precio (evita cifras engañosas)."""
        win = [x for x in history if not start or x["date"] >= start]
        if any(x.get("partial") for x in win):
            return None
        return twr(history, flows, start=start)
    total = w()
    res = {
        "daily": w(ago(1)) if len(history) > 1 else None,
        "week": w(ago(7)),
        "month": w(ago(30)),
        # desde el último cierre del mes anterior (como YTD), para no perder la primera sesión del mes
        "mtd": w((t.replace(day=1) - timedelta(days=1)).isoformat()) if history[-1]["date"] >= t.replace(day=1).isoformat() else None,
        "ytd": w((t.replace(month=1, day=1) - timedelta(days=1)).isoformat()),
        "year": w(ago(365)),
        "since_inception_twr": total,
        "annualized_twr": ((1 + total) ** (1 / years) - 1) if (total is not None and years >= 1) else None,
        "years": years,
    }
    return res


# ---------------------------------------------------------------- estadística

def returns_from_prices(vals: list[float]) -> list[float]:
    return [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals)) if vals[i - 1]]


def stdev(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def correlation(a: list[float], b: list[float]) -> float | None:
    n = min(len(a), len(b))
    if n < 10:
        return None
    a, b = a[-n:], b[-n:]
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return cov / math.sqrt(va * vb) if va > 0 and vb > 0 else None


def max_drawdown(vals: list[float]) -> float:
    peak, mdd = -math.inf, 0.0
    for v in vals:
        peak = max(peak, v)
        if peak > 0:
            mdd = min(mdd, v / peak - 1)
    return mdd


def cagr(first: float, last: float, years: float) -> float | None:
    if first is None or last is None or first <= 0 or last <= 0 or years <= 0:
        return None
    return (last / first) ** (1 / years) - 1
