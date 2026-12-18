"""Informes diarios, semanales y mensuales (Markdown), guardados en la base y en data/reports."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from . import alerts, audit, config, db, llm, risk, state
from .assistant import _eur, _pct
from .data import macro


def generate(kind: str = "diario") -> dict:
    days = {"diario": 1, "semanal": 7, "mensual": 31}.get(kind, 1)
    st = state.current()
    s = st["summary"]
    ret = state.returns()
    since = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)).isoformat()
    r = risk.analyze(st)
    lines = [f"# Informe {kind} · Rodrigo Investment Management", f"_Generado: {datetime.now():%Y-%m-%d %H:%M} · "
             f"última sincronización: {s.get('last_sync') or 'nunca'}_", "",
             "## Situación", f"- Patrimonio total: **{_eur(s['total_eur'])}**",
             f"- Aportado neto: {_eur(s['contributed_eur'])} · Coste de posiciones: {_eur(s['cost_eur'])} · Valor de mercado: {_eur(s['market_value_eur'])}",
             f"- Efectivo: {_eur(s['cash_eur'])}", f"- Ganancia/pérdida total: {_eur(s['total_pnl_eur'])} ({_pct(s['total_return_pct'])})",
             f"- Rentabilidad TWR · día: {_pct(ret.get('daily'))} · mes: {_pct(ret.get('month'))} · año: {_pct(ret.get('year'))}", ""]
    if st["positions"]:
        lines += ["## Posiciones", "| Activo | Valor | P/G | Peso | Día |", "|---|---:|---:|---:|---:|"]
        for p in st["positions"]:
            lines.append(f"| {p['ticker']} | {_eur(p['market_value_eur'])} | {_pct(p['pnl_pct'])} | {_pct(p['weight'])} | {_pct(p['day_change_pct'])} |")
        lines.append("")
    lines += ["## Riesgos"] + ([f"- [{f['level']}] {f['message']}" for f in r["findings"]] or ["- Sin incidencias según los límites."]) + [""]
    al = alerts.active(15)
    if al:
        lines += ["## Alertas activas"] + [f"- [{a['level']}] {a['message']}" for a in al] + [""]
    nw = db.q("SELECT title, source, url, impact, tickers, published FROM news WHERE fetched_at >= ? AND flagged=0 "
              "AND (categories LIKE '%mis-inversiones%' OR categories LIKE '%investigando%' OR categories LIKE '%oficial%') "
              "ORDER BY published DESC LIMIT 15", (since.replace("T", " ")[:19],))
    if nw:
        lines += ["## Noticias relevantes (titulares externos; impacto = estimación automática)"]
        lines += [f"- {n['title']} — {n['source']} ({(n['published'] or '')[:10]}) [{n['impact']}] {n['url']}" for n in nw] + [""]
    ml = [m for m in macro.latest() if m["value"] is not None]
    if ml:
        lines += ["## Macro"] + [f"- {m['name']}: {m['value']:.2f}{m['unit']} ({m['date']}, {m['source']})" for m in ml] + [""]
    pend = db.q("SELECT id,ticker,side,quantity FROM orders WHERE status='pendiente'")
    if pend:
        lines += ["## Órdenes pendientes de tu autorización"] + [f"- #{o['id']} {'compra' if o['side']=='buy' else 'venta'} {o['quantity']:g} {o['ticker']}" for o in pend] + [""]
    narrative = llm.aux("Resume en 5 viñetas, en español, los puntos clave de este informe sin añadir datos nuevos:\n" + "\n".join(lines))
    if narrative:
        lines += ["## Resumen (generado por modelo local, verificar)", narrative, ""]
    lines += ["---", "_Este informe es informativo, no constituye asesoramiento financiero. Datos: Yahoo Finance, BCE, SEC EDGAR, FRED y fuentes RSS citadas._"]
    content = "\n".join(lines)
    title = f"Informe {kind} {date.today().isoformat()}"
    rid = db.run("INSERT INTO reports(kind,created_at,title,content) VALUES(?,?,?,?)", (kind, audit.now_iso(), title, content))
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / f"{date.today().isoformat()}-{kind}.md").write_text(content, encoding="utf-8")
    return {"id": rid, "title": title, "content": content}
