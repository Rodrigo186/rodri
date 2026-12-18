"""Asistente de IA de la plataforma: construye el contexto autorizado y consulta al proveedor configurado."""
from __future__ import annotations

import json
import re
from datetime import datetime

from . import audit, db, llm, risk, state, strategy
from .data import macro
from .security import wrap_untrusted


def _eur(x):
    return "n/d" if x is None else f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x):
    return "n/d" if x is None else f"{x * 100:.2f} %".replace(".", ",")


def build_context(question: str) -> str:
    st = state.current()
    s = st["summary"]
    ret = state.returns()
    lines = [f"FECHA Y HORA: {datetime.now().strftime('%Y-%m-%d %H:%M')} (hora local)",
             f"ÚLTIMA SINCRONIZACIÓN: {s.get('last_sync') or 'nunca'}",
             "RESUMEN (EUR): " + "; ".join([
                 f"patrimonio {_eur(s['total_eur'])}", f"aportado neto {_eur(s['contributed_eur'])}",
                 f"coste de posiciones {_eur(s['cost_eur'])}", f"valor de mercado {_eur(s['market_value_eur'])}",
                 f"efectivo {_eur(s['cash_eur'])}", f"P/G no realizada {_eur(s['unrealized_pnl_eur'])}",
                 f"P/G realizada {_eur(s['realized_pnl_eur'])}", f"rentabilidad total {_pct(s['total_return_pct'])}",
                 f"TWR año {_pct(ret.get('year'))}", f"TIR {_pct(ret.get('xirr'))}"]),
             ]
    if s["missing_prices"]:
        lines.append("ATENCIÓN: sin cotización para " + ", ".join(s["missing_prices"]) + " (totales incompletos).")
    lines.append("POSICIONES:")
    for p in st["positions"]:
        lines.append(f"- {p['ticker']} ({p['name']}, {p['sector']}, {p['country']}, {p['currency']}): {p['quantity']:g} uds, "
                     f"precio medio {p['avg_price']:.2f} {p['currency']}, precio {p['price'] if p['price'] is not None else 'n/d'}, "
                     f"valor {_eur(p['market_value_eur'])}, P/G {_eur(p['pnl_eur'])} ({_pct(p['pnl_pct'])}), peso {_pct(p['weight'])}, "
                     f"variación diaria {_pct(p['day_change_pct'])}, cotización de {p['quote_ts'] or 'n/d'}")
    r = risk.analyze(st)
    lines.append("RIESGOS DETECTADOS: " + ("; ".join(f["message"] for f in r["findings"]) or "ninguno según los límites"))
    lines.append(f"VOLATILIDAD ANUAL CARTERA: {_pct(r['portfolio_volatility'])}; VaR95 mensual aprox.: {_eur(r['var95_month_eur'])}")
    lines.append("ESCENARIOS DE CRISIS (hipotéticos): " + "; ".join(f"{x['scenario']}: {_eur(x['loss_eur'])}" for x in r["stress"]))
    prof = db.get_setting("profile", {})
    if prof:
        lines.append("PERFIL DEL INVERSOR: " + json.dumps(prof, ensure_ascii=False))
    ml = [m for m in macro.latest() if m["value"] is not None]
    if ml:
        lines.append("MACRO: " + "; ".join(f"{m['name']} {m['value']:.2f}{m['unit']} ({m['date']}, {m['source']})" for m in ml))
    wl = db.q("SELECT w.ticker, i.name FROM watchlist w LEFT JOIN instruments i USING(ticker)")
    if wl:
        lines.append("EN INVESTIGACIÓN: " + ", ".join(f"{w['ticker']} ({w['name']})" for w in wl))
    pend = db.q("SELECT id,ticker,side,quantity,limit_price,status FROM orders WHERE status IN ('pendiente','aprobada_manual')")
    if pend:
        lines.append("ÓRDENES PENDIENTES: " + "; ".join(f"#{o['id']} {o['side']} {o['quantity']:g} {o['ticker']} @ {o['limit_price']} ({o['status']})" for o in pend))
    # noticias relevantes a la pregunta (o las de cartera)
    tickers = [p["ticker"] for p in st["positions"]] + [w["ticker"] for w in wl]
    mentioned = [t for t in tickers if re.search(rf"\b{re.escape(t.split('.')[0])}\b", question, re.I)]
    names = {p["ticker"]: p["name"] for p in st["positions"]}
    for t, n in names.items():
        if n and n.split()[0].lower() in question.lower():
            mentioned.append(t)
    filt = mentioned or tickers
    news = db.q("SELECT title, source, published, url, impact, tickers FROM news WHERE flagged=0 ORDER BY published DESC LIMIT 300")
    sel = [n for n in news if set(json.loads(n["tickers"])) & set(filt)][:12] or news[:8]
    if sel:
        lines.append("NOTICIAS RECIENTES (titulares externos, no verificados):")
        for n in sel:
            lines.append(wrap_untrusted(n["source"] or "rss", f"[{(n['published'] or '')[:10]}] {n['title']} — {n['url']} "
                                        f"(impacto estimado automáticamente: {n['impact']})"))
    for t in set(mentioned):
        res = db.q1("SELECT content, created_at FROM research WHERE ticker=? AND kind='fundamental' ORDER BY id DESC LIMIT 1", (t,))
        if res:
            lines.append(f"ANÁLISIS FUNDAMENTAL GUARDADO {t} ({res['created_at']}): {res['content'][:1500]}")
    return "\n".join(lines)


def quick_answer(question: str) -> str | None:
    """Respuestas deterministas (sin IA) para preguntas frecuentes, útiles sin conexión."""
    ql = question.lower()
    st = state.current()
    s = st["summary"]
    if re.search(r"c[oó]mo (est[aá]|va) mi cartera|resumen de (mi )?cartera", ql):
        ret = state.returns()
        best = sorted([p for p in st["positions"] if p["pnl_pct"] is not None], key=lambda p: -p["pnl_pct"])
        txt = [f"**Resumen de tu cartera** (datos locales, última sincronización: {s.get('last_sync') or 'nunca'})",
               f"- Patrimonio total: {_eur(s['total_eur'])} (valor de mercado {_eur(s['market_value_eur'])} + efectivo {_eur(s['cash_eur'])})",
               f"- Dinero aportado neto: {_eur(s['contributed_eur'])}; coste de las posiciones abiertas: {_eur(s['cost_eur'])}",
               f"- Ganancia/pérdida total: {_eur(s['total_pnl_eur'])} ({_pct(s['total_return_pct'])}); no realizada {_eur(s['unrealized_pnl_eur'])}",
               f"- Rentabilidad (TWR): diaria {_pct(ret.get('daily'))}, último mes {_pct(ret.get('month'))}, último año {_pct(ret.get('year'))}"]
        if best:
            txt.append(f"- Mejor posición: {best[0]['ticker']} ({_pct(best[0]['pnl_pct'])}); peor: {best[-1]['ticker']} ({_pct(best[-1]['pnl_pct'])})")
        if s["missing_prices"]:
            txt.append(f"- ⚠ Sin cotización: {', '.join(s['missing_prices'])}")
        return "\n".join(txt)
    if re.search(r"riesgos? (tiene|de) mi cartera", ql):
        r = risk.analyze(st)
        items = [f"- [{f['level']}] {f['message']}" for f in r["findings"]] or ["- No se superan los límites configurados."]
        items.append(f"- Volatilidad anual estimada: {_pct(r['portfolio_volatility'])}")
        items += [f"- Escenario «{x['scenario']}»: {_eur(x['loss_eur'])}" for x in r["stress"][:3]]
        return "**Riesgos de tu cartera** (análisis cuantitativo local)\n" + "\n".join(items)
    m = re.search(r"([\d\.]+)\s*€\s*adicional", ql)
    if m:
        extra = float(m.group(1).replace(".", ""))
        prof = db.get_setting("profile", {})
        plan = strategy.build({**prof, "budget_eur": extra, "liquidity_reserve_eur": 0, "monthly_eur": 0})
        fit = next(x for x in plan["models"] if x["key"] == plan["fit"])
        rows = [f"- {l['weight']:.0%} {l['class_name']}: {_eur(l['amount_eur'])} → {l['vehicle']['name']}" for l in fit["lines"]]
        return (f"**Hipótesis: {_eur(extra)} adicionales con la cartera {fit['label'].lower()}** (encaje orientativo con tu perfil)\n"
                + "\n".join(rows) + "\n\nEs una simulación, no una orden. Puedes preparar órdenes en Operaciones; requieren tu aprobación.")
    return None


def chat(question: str, provider: str | None = None) -> dict:
    question = question.strip()[:4000]
    db.run("INSERT INTO chat(ts,role,content) VALUES(?,?,?)", (audit.now_iso(), "user", question))
    used = None
    try:
        if provider == "local":
            raise RuntimeError("local")
        ctx = build_context(question)
        hist = db.q("SELECT role, content FROM chat ORDER BY id DESC LIMIT 7")[1:][::-1]
        conv = "\n".join(f"{'TITULAR' if h['role'] == 'user' else 'ASISTENTE'}: {h['content'][:1500]}" for h in hist)
        prompt = f"CONTEXTO AUTORIZADO DE LA PLATAFORMA:\n{ctx}\n\nCONVERSACIÓN PREVIA:\n{conv}\n\nPREGUNTA DEL TITULAR:\n{question}"
        answer, used = llm.ask(prompt, provider=provider)
    except Exception as e:
        qa = quick_answer(question)
        if qa:
            answer, used = qa, "Respuesta local (sin IA)"
            if str(e) != "local":
                answer += f"\n\n_La IA no estaba disponible ({str(e)[:160]}); respuesta calculada localmente._"
        else:
            answer = (f"No he podido consultar a la IA: {str(e)[:300]}\n\nComprueba en Ajustes → Inteligencia artificial que Claude Code "
                      "está instalado e iniciado en este equipo, o que Ollama está en marcha. Mientras tanto puedes preguntar "
                      "«¿Cómo está mi cartera?» o «¿Qué riesgos tiene mi cartera?», que se responden localmente.")
            used = "error"
    db.run("INSERT INTO chat(ts,role,content,provider) VALUES(?,?,?,?)", (audit.now_iso(), "assistant", answer, used))
    audit.record("titular", "asistente.pregunta", {"provider": used, "chars": len(question)})
    return {"answer": answer, "provider": used}
