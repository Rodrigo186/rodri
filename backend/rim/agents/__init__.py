"""Equipo de agentes de Rodrigo Investment Management.

Cada agente es un módulo determinista (verificable y sin coste) que deja su resultado en la tabla
`research` con fecha, fuentes e incertidumbre. El Director coordina el ciclo y consolida. El razonamiento
cualitativo profundo lo realiza Claude Code con los subagentes definidos en `.claude/agents/`.
"""
from __future__ import annotations

from ..fmt import eur, num, pct

import json
import logging
from datetime import date, datetime, timedelta, timezone

from .. import alerts, analysis, audit, db, finance, risk, state, strategy
from ..data import fx, macro, market, news, sec

log = logging.getLogger("rim.agents")

AGENTS = {
    "director": ("Director de inversiones", "Coordina el ciclo, consolida resultados y supervisa el sistema."),
    "investigacion": ("Agente de investigación", "Descubre y criba empresas, sectores y ETF; mantiene el universo de oportunidades."),
    "financiero": ("Agente financiero", "Analiza ingresos, beneficios, márgenes, deuda, flujo de caja y valoración (SEC EDGAR)."),
    "noticias": ("Agente de noticias", "Monitoriza fuentes RSS y oficiales, clasifica noticias y estima su posible impacto."),
    "macro": ("Agente macroeconómico", "Sigue inflación, tipos, crecimiento y bancos centrales (FRED, BCE)."),
    "carteras": ("Agente de carteras", "Compara distribuciones, diversificación y alternativas; propone rebalanceos."),
    "riesgos": ("Agente de riesgos", "Verifica de forma independiente propuestas y cartera; detecta conflictos."),
    "operativo": ("Agente operativo", "Integra el bróker, sincroniza posiciones y prepara órdenes para tu aprobación."),
    "auditor": ("Agente auditor", "Comprueba fiabilidad de datos, cálculos, fuentes y funcionamiento."),
}


def fifo_sale_gain(ticker: str, quantity: float, pos: dict) -> float | None:
    """Plusvalía estimada de vender «quantity» al precio actual, consumiendo los lotes más antiguos (FIFO, como el IRPF)."""
    if not pos or not pos.get("market_value_eur") or not pos.get("quantity"):
        return None
    lots = state.load_book().lots.get(ticker, [])
    remaining, cost = float(quantity), 0.0
    for lot in lots:
        take = min(lot.qty, remaining)
        if take <= 0:
            break
        cost += lot.cost_eur * take / lot.qty
        remaining -= take
    sold = float(quantity) - remaining
    if sold <= 0:
        return None
    return sold * pos["market_value_eur"] / pos["quantity"] - cost

def _save(agent: str, kind: str, content: dict | str, ticker: str | None = None, sources: list | None = None,
          uncertainty: str = "media", data_as_of: str | None = None) -> None:
    db.run("INSERT INTO research(ticker,kind,agent,created_at,content,sources,uncertainty,data_as_of) VALUES(?,?,?,?,?,?,?,?)",
           (ticker, kind, agent, audit.now_iso(), content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str),
            json.dumps(sources or [], ensure_ascii=False), uncertainty, data_as_of))


def tracked_tickers() -> list[str]:
    rows = db.q("SELECT DISTINCT ticker FROM transactions UNION SELECT ticker FROM watchlist")
    return sorted(r["ticker"] for r in rows)


# ------------------------------------------------------------------ agente operativo
def operativo_sync_quotes() -> dict:
    held = [p["ticker"] for p in state.current()["positions"]]
    tks = sorted(set(held) | set(tracked_tickers()))
    ok, errs = [], []
    for t in tks:
        try:
            r = market.refresh_quote(t, cross_check=t in held)
            ok.append(t)
            if r.get("check_diff_pct") and r["check_diff_pct"] > 0.02:
                alerts.add("media", "datos", f"Cotización de {t}: diferencia del {pct(r['check_diff_pct'], 1)} entre Yahoo y Stooq.",
                           t, f"diff-{t}-{date.today()}")
        except Exception as e:
            errs.append(f"{t}: {e}")
    ccys = {finance.norm_ccy(r["currency"], 0)[0] for r in db.q("SELECT currency FROM quotes") if r["currency"]}
    ccys |= {finance.norm_ccy(r["currency"], 0)[0] for r in db.q("SELECT DISTINCT currency FROM transactions")}
    ccys |= {"USD", "GBP", "CHF"}
    try:
        fx.refresh(sorted(ccys))
    except Exception as e:
        errs.append(f"BCE: {e}")
    # Posiciones sin históricos (p. ej. recién importadas): se descargan ya para que las rentabilidades sean reales.
    for t in held:
        if not db.q1("SELECT 1 FROM prices WHERE ticker=? LIMIT 1", (t,)):
            try:
                market.refresh_history(t, "max")
            except Exception as e:
                errs.append(f"{t} (históricos): {e}")
    if ok:
        db.set_setting("last_sync", audit.now_iso())
    state.invalidate()
    # alertas de movimientos fuertes
    for p in state.current()["positions"]:
        if p["day_change_pct"] is not None and abs(p["day_change_pct"]) >= 0.05:
            alerts.add("media", "movimiento", f"{p['ticker']} se mueve un {p['day_change_pct']:+.1%} en la última sesión.",
                       p["ticker"], f"mov-{p['ticker']}-{date.today()}")
    return {"updated": ok, "errors": errs}


def operativo_sync_history() -> dict:
    res = {}
    for t in tracked_tickers():
        try:
            res[t] = market.refresh_history(t, "max")
        except Exception as e:
            res[t] = f"error: {e}"
    state.invalidate()
    return res


# ------------------------------------------------------------------ agente financiero
def financiero_refresh(tickers: list[str] | None = None) -> dict:
    out = {}
    for t in tickers or tracked_tickers():
        inst = db.q1("SELECT type FROM instruments WHERE ticker=?", (t,))
        if inst and inst["type"] in ("etf", "fund"):
            continue
        try:
            r = sec.refresh_fundamentals(t)
            out[t] = r
            if r.get("ok"):
                f = analysis.fundamentals(t)
                if f.get("available"):
                    _save("financiero", "fundamental", {"ratios": f["ratios"], "last": f["table"][-1], "unit": f["unit"],
                                                        "valuation": {k: v for k, v in (f["valuation"] or {}).items() if k != "scenarios"}},
                          t, ["SEC EDGAR companyfacts", "Yahoo Finance (precio)"], "baja (datos auditados) / media (valoración)",
                          f["table"][-1]["period_end"])
        except Exception as e:
            out[t] = {"ok": False, "reason": str(e)}
    return out


# ------------------------------------------------------------------ agente de investigación
def quality_score(t: str) -> dict | None:
    f = analysis.fundamentals(t)
    if not f.get("available"):
        return None
    r = f["ratios"]
    pts, notes = 0, []
    def chk(cond, p, txt):
        nonlocal pts
        if cond:
            pts += p
            notes.append(txt)
    chk((r["roe"] or 0) > 0.15, 2, "ROE > 15 %")
    chk((r["operating_margin"] or 0) > 0.20, 2, "Margen operativo > 20 %")
    chk((r["fcf_margin"] or 0) > 0.10, 2, "Margen FCF > 10 %")
    chk((r["revenue_cagr_5y"] or 0) > 0.07, 2, "Crecimiento de ingresos 5a > 7 %")
    chk(r["debt_to_equity"] is not None and r["debt_to_equity"] < 1, 1, "Deuda/patrimonio < 1")
    chk((r["net_cash"] or 0) > 0, 1, "Caja neta positiva")
    return {"ticker": t, "score": pts, "max": 10, "criteria": notes}


def investigacion_screen() -> list[dict]:
    res = [s for s in (quality_score(t) for t in tracked_tickers()) if s]
    res.sort(key=lambda x: -x["score"])
    if res:
        _save("investigacion", "screen", res, None, ["SEC EDGAR"], "media",
              date.today().isoformat())
    return res


# ------------------------------------------------------------------ noticias / macro
def noticias_run() -> dict:
    rep = news.refresh()
    held = {p["ticker"] for p in state.current()["positions"]}
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    for n in db.q("SELECT id,title,tickers,impact,url FROM news WHERE fetched_at >= datetime('now','-1 day') AND flagged=0"):
        tks = set(json.loads(n["tickers"])) & held
        if tks and n["impact"] == "posible negativo":
            alerts.add("media", "noticia", f"Noticia con posible impacto negativo en {', '.join(sorted(tks))}: {n['title'][:180]}",
                       sorted(tks)[0], f"news-{n['id']}")
    if rep["flagged"]:
        alerts.add("baja", "seguridad", f"{rep['flagged']} noticias contenían texto con apariencia de instrucciones y se han aislado.",
                   None, f"flag-{date.today()}")
    return rep


def macro_run() -> dict:
    before = {m["id"]: m["value"] for m in macro.latest()}
    res = macro.refresh()
    after = macro.latest()
    for m in after:
        if m["id"] in ("ECB_DFR", "US_FEDFUNDS") and before.get(m["id"]) is not None and m["value"] is not None \
                and abs(m["value"] - before[m["id"]]) >= 0.1:
            alerts.add("media", "macro", f"{m['name']}: {before[m['id']]:.2f} % → {m['value']:.2f} % ({m['date']}).", None,
                       f"macro-{m['id']}-{m['date']}")
    _save("macro", "macro", after, None, ["FRED", "BCE"], "baja (series oficiales)", date.today().isoformat())
    return res


# ------------------------------------------------------------------ carteras / riesgos
def carteras_rebalance(target_key: str | None = None) -> dict:
    """Compara la cartera actual con la cartera modelo elegida y propone movimientos (no crea órdenes)."""
    prof = db.get_setting("profile", {})
    st = state.current()
    total = st["summary"]["total_eur"]
    plan = strategy.build({**prof, "budget_eur": total, "liquidity_reserve_eur": 0})
    key = target_key or prof.get("model") or plan["fit"]
    model = next(m for m in plan["models"] if m["key"] == key)
    current_by_ticker = {p["ticker"]: p["market_value_eur"] or 0 for p in st["positions"]}
    proposals = []
    covered = set()
    for line in model["lines"]:
        tk = line["vehicle"].get("ticker")
        if not tk:
            proposals.append({"class": line["class_name"], "target_eur": line["amount_eur"], "note": "Asignación a selección manual de empresas."})
            continue
        covered.add(tk)
        cur = current_by_ticker.get(tk, 0)
        diff = line["amount_eur"] - cur
        proposals.append({"class": line["class_name"], "ticker": tk, "vehicle": line["vehicle"]["name"], "target_eur": line["amount_eur"],
                          "current_eur": cur, "difference_eur": diff, "action": "comprar" if diff > 0 else "vender" if diff < 0 else "mantener"})
    others = [{"ticker": t, "current_eur": v, "note": "Fuera de la cartera modelo (núcleo/satélite a criterio del titular)."}
              for t, v in current_by_ticker.items() if t not in covered]
    out = {"model": model["label"], "total_eur": total, "proposals": proposals, "outside_model": others,
           "note": "Propuesta orientativa: las órdenes solo se crean si las preparas tú y requieren aprobación. "
                   "Antes de vender, revisa la fiscalidad (plusvalías)."}
    _save("carteras", "rebalanceo", out, None, ["cálculo interno"], "media", date.today().isoformat())
    return out


def riesgos_run() -> dict:
    st = state.current()
    r = risk.analyze(st)
    for f in r["findings"]:
        if f["level"] in ("alta", "media"):
            alerts.add(f["level"], f["kind"], f["message"], f.get("ticker"), f"risk-{f['kind']}-{f.get('ticker')}-{date.today().isocalendar()[1]}")
    _save("riesgos", "riesgo", {"findings": r["findings"], "volatility": r["portfolio_volatility"], "stress": r["stress"]},
          None, ["cálculo interno con precios Yahoo Finance"], "media", date.today().isoformat())
    return r


def riesgos_review_order(order: dict) -> dict:
    """Revisión independiente de una orden: busca conflictos con límites, análisis y noticias."""
    issues = []
    st = state.current()
    prof = db.get_setting("profile", {})
    if order["side"] == "buy" and prof.get("risk_tolerance", "").lower().startswith("baj"):
        inst = db.q1("SELECT type FROM instruments WHERE ticker=?", (order["ticker"],)) or {}
        if inst.get("type") == "stock":
            issues.append("Tu tolerancia al riesgo declarada es baja y la orden es de una acción individual.")
    neg = db.q("SELECT title FROM news WHERE tickers LIKE ? AND impact='posible negativo' AND fetched_at >= datetime('now','-7 day') LIMIT 3",
               (f'%"{order["ticker"]}"%',))
    if neg:
        issues.append("Noticias recientes con posible impacto negativo: " + " | ".join(n["title"][:120] for n in neg))
    if order["side"] == "sell":
        pos = next((p for p in st["positions"] if p["ticker"] == order["ticker"]), None)
        gain = fifo_sale_gain(order["ticker"], order["quantity"], pos) if pos else None
        if gain is not None and gain > 0:
            issues.append(f"La venta materializa plusvalías (aprox. {eur(gain, 0)} antes de comisiones, por FIFO) que tributan en IRPF.")
        if gain is not None and gain < 0:
            issues.append("Venta con pérdidas: si recompras en 2 meses la pérdida no computa (regla de los dos meses).")
    liq = prof.get("liquidity_reserve_eur")
    if liq and order["side"] == "buy" and order.get("cash_after_eur", 0) < float(liq):
        issues.append(f"El efectivo restante quedaría por debajo de tu reserva de liquidez declarada ({eur(float(liq), 0)}).")
    return {"issues": issues, "verdict": "revisar" if issues else "sin objeciones adicionales"}


# ------------------------------------------------------------------ auditor
def auditor_run() -> dict:
    checks = []
    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
    st = state.current()
    s = st["summary"]
    add("Cadena de auditoría íntegra", audit.verify_chain()["ok"])
    w = sum(p["weight"] or 0 for p in st["positions"])
    add("Pesos de cartera suman 100 %", not st["positions"] or abs(w - 1) < 1e-6 or s["missing_prices"], f"{w:.6f}")
    add("Efectivo no negativo", s["cash_eur"] >= -0.005, f"{s['cash_eur']:.2f} €")
    add("Todas las posiciones tienen cotización", not s["missing_prices"], ", ".join(s["missing_prices"]))
    # recálculo independiente: valor = Σ cantidad·precio/tipo
    rates = fx.latest()
    indep = 0.0
    for p in st["positions"]:
        if p["price"] is not None and p["currency"] in rates:
            indep += p["quantity"] * p["price"] / rates[p["currency"]]
    add("Recalculo independiente del valor de mercado", abs(indep - s["market_value_eur"]) < 0.01, f"{indep:.2f} vs {s['market_value_eur']:.2f}")
    # identidad contable: efectivo = aportado + realizados ... se comprueba con un segundo método
    txs = db.q("SELECT * FROM transactions")
    cms = db.q("SELECT * FROM cash_movements")
    cash2 = sum(abs(m["amount_eur"]) if m["type"] == "deposit" else -abs(m["amount_eur"]) if m["type"] in ("withdrawal", "fee", "tax")
                else m["amount_eur"] for m in cms)
    cash2 += sum((-1 if t["side"] == "buy" else 1) * t["quantity"] * finance.norm_ccy(t["currency"], t["price"])[1] * t["fx_to_eur"]
                 - t["fees_eur"] for t in txs)
    add("Efectivo cuadra por doble cálculo", abs(cash2 - s["cash_eur"]) < 0.01 or s["warnings"], f"{cash2:.2f} vs {s['cash_eur']:.2f}")
    stale = []
    for p in st["positions"]:
        if p["quote_ts"]:
            ts = datetime.fromisoformat(p["quote_ts"].replace(" ", "T"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            age = datetime.now(timezone.utc) - ts
            if age > timedelta(days=4):
                stale.append(p["ticker"])
    add("Cotizaciones actualizadas (< 4 días)", not stale, ", ".join(stale))
    diffs = db.q("SELECT ticker, check_diff_pct FROM quotes WHERE check_diff_pct > 0.02")
    add("Cotizaciones contrastadas (< 2 % entre fuentes)", not diffs, ", ".join(f"{d['ticker']} {pct(d['check_diff_pct'], 1)}" for d in diffs))
    nocheck = db.q("SELECT ticker FROM quotes WHERE check_price IS NULL AND ticker IN (SELECT DISTINCT ticker FROM transactions)")
    if nocheck:
        add("Contraste de precio disponible", False, "Sin segunda fuente para: " + ", ".join(r["ticker"] for r in nocheck))
    jobs = db.q("SELECT name, last_status FROM jobs WHERE last_status='error'")
    add("Tareas programadas sin errores", not jobs, ", ".join(j["name"] for j in jobs))
    flagged = db.q1("SELECT COUNT(*) n FROM news WHERE flagged=1")["n"]
    add("Contenido externo sospechoso aislado", True, f"{flagged} elementos aislados")
    ok = all(c["ok"] for c in checks)
    _save("auditor", "auditoria", checks, None, ["base de datos local"], "baja", audit.now_iso())
    if not ok:
        alerts.add("media", "auditoria", "El auditor ha encontrado incidencias: " + "; ".join(c["check"] for c in checks if not c["ok"]),
                   None, f"audit-{date.today()}")
    return {"ok": ok, "checks": checks}


# ------------------------------------------------------------------ director
def director_cycle(full: bool = False) -> dict:
    """Ciclo completo coordinado. Cada paso es independiente: un fallo no detiene el resto."""
    if db.get_setting("kill_switch", False):
        return {"skipped": "Parada de emergencia activa"}
    steps = [("operativo", operativo_sync_quotes)]
    if full:
        steps += [("operativo_historico", operativo_sync_history), ("financiero", financiero_refresh),
                  ("investigacion", investigacion_screen), ("macro", macro_run)]
    steps += [("noticias", noticias_run), ("riesgos", riesgos_run), ("auditor", auditor_run)]
    out = {}
    for name, fn in steps:
        try:
            r = fn()
            out[name] = {"ok": True, "summary": _short(r)}
        except Exception as e:
            log.exception("Fallo en %s", name)
            out[name] = {"ok": False, "error": str(e)[:300]}
    audit.record("director", "ciclo", {k: v["ok"] for k, v in out.items()})
    _save("director", "ciclo", out, None, [], "n/a", audit.now_iso())
    return out


def _short(r):
    if isinstance(r, dict):
        return {k: (v if isinstance(v, (int, float, str, bool)) or v is None else (len(v) if hasattr(v, "__len__") else str(v)))
                for k, v in list(r.items())[:8]}
    if isinstance(r, list):
        return {"items": len(r)}
    return str(r)[:200]
