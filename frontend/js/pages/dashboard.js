import { api, esc, eur, pct, cls, dt, ago, chart, axis, cssVar, donut, logo, emptyState, SIDE, qty, busy, toast } from "../core.js";

export default async function (view, _arg, alive) {
  const d = await api("/dashboard");
  if (!alive()) return;
  const s = d.summary, r = d.returns;
  const kpi = (label, value, delta = "", hint = "", hero = false) =>
    `<div class="card kpi ${hero ? "hero" : ""}"><div class="label">${label}</div><div class="value">${value}</div>${delta ? `<div class="delta">${delta}</div>` : ""}${hint ? `<div class="hint">${hint}</div>` : ""}</div>`;
  const noData = !s.positions && !s.contributed_eur;
  view.innerHTML = `
  <div class="page-head"><div><h1>Mi portafolio</h1>
    <div class="sub">Última sincronización: <b>${s.last_sync ? dt(s.last_sync, true) : "nunca"}</b> (${esc(ago(s.last_sync))})
    ${s.oldest_quote ? ` · cotización más antigua: ${dt(s.oldest_quote, true)}` : ""}</div></div>
    <div class="actions">${d.kill_switch ? '<span class="badge red">Parada de emergencia activa</span>' : ""}${d.read_only ? '<span class="badge amber">Solo lectura</span>' : ""}</div></div>
  ${!d.profile_set ? `<div class="notice warn" style="margin-bottom:16px">Completa tu <a class="link" href="#/estrategia">perfil de inversor</a> (presupuesto, aportaciones, horizonte, riesgo) para personalizar las carteras modelo y el análisis.</div>` : ""}
  ${noData ? `<div class="notice" style="margin-bottom:16px">Todavía no hay movimientos registrados. Importa tu historial en <a class="link" href="#/movimientos">Movimientos</a> (CSV) o registra tus aportaciones y compras manualmente.</div>` : ""}
  ${s.missing_prices.length ? `<div class="notice warn" style="margin-bottom:16px">Sin cotización actual para ${esc(s.missing_prices.join(", "))}: el patrimonio mostrado es incompleto. Pulsa «Sincronizar».</div>` : ""}
  <div class="card budget" style="margin-bottom:16px"><div class="card-head"><h2>Presupuesto de inversión</h2>
      <div class="right"><span class="small muted">Presupuesto registrado: <b>${eur(d.profile_budget || 0, 0)}</b> · efectivo disponible: <b>${eur(s.cash_eur, 0)}</b></span></div></div>
    <form id="bud" class="row" style="gap:10px;align-items:flex-end;flex-wrap:wrap">
      <label class="f" style="width:190px">Importe (€)<input name="amount" type="number" min="1" step="0.01" placeholder="p. ej. 10000" required></label>
      <label class="f" style="width:170px">Fecha<input name="date" type="date" value="${new Date().toISOString().slice(0, 10)}"></label>
      <label class="f" style="flex:1;min-width:200px">Nota (opcional)<input name="note" maxlength="200" placeholder="Presupuesto inicial, aportación de enero…"></label>
      <button class="btn primary">Añadir al presupuesto</button></form>
    <div class="xs muted" style="margin-top:8px">Solo lo anota en la plataforma como aportación (efectivo disponible para analizar y simular compras). <b>No mueve dinero</b>: no hay ningún banco ni bróker conectado y las operaciones con dinero real están desactivadas.</div></div>
  <div class="grid g4">
    ${kpi("Patrimonio total", eur(s.total_eur), `<span class="${cls(s.total_pnl_eur)}">${eur(s.total_pnl_eur)} · ${pct(s.total_return_pct, 2, true)}</span> sobre lo aportado`, "Valor de mercado + efectivo", true)}
    ${kpi("Capital aportado (neto)", eur(s.contributed_eur), "", `Aportaciones ${eur(s.deposits_eur, 0)} − retiradas ${eur(s.withdrawals_eur, 0)}`)}
    ${kpi("Capital invertido (coste)", eur(s.cost_eur), "", "Coste de adquisición FIFO de las posiciones abiertas, con comisiones")}
    ${kpi("Valor de mercado", eur(s.market_value_eur), `<span class="${cls(s.unrealized_pnl_eur)}">${eur(s.unrealized_pnl_eur)} no realizado</span>`, "Cotización actual × acciones, en EUR")}
    ${kpi("Efectivo disponible", eur(s.cash_eur), "", "Según movimientos registrados")}
    ${kpi("Beneficio / pérdida", `<span class="${cls(s.total_pnl_eur)}">${eur(s.total_pnl_eur)}</span>`, `Realizado ${eur(s.realized_pnl_eur)} · dividendos ${eur(s.dividends_eur)}`, `Comisiones pagadas ${eur(s.fees_eur)}`)}
    ${kpi("Rentabilidad diaria / mensual", `<span class="${cls(r.daily)}">${pct(r.daily, 2, true)}</span>`, `<span class="${cls(r.month)}">${pct(r.month, 2, true)}</span> últimos 30 días · <span class="${cls(r.mtd)}">${pct(r.mtd, 2, true)}</span> mes en curso`, "Ponderada por tiempo (TWR)")}
    ${kpi("Rentabilidad anual", `<span class="${cls(r.year)}">${pct(r.year, 2, true)}</span>`, `Año en curso <span class="${cls(r.ytd)}">${pct(r.ytd, 2, true)}</span> · TIR <span class="${cls(r.xirr)}">${pct(r.xirr, 2, true)}</span>`,
        r.annualized_twr != null ? `Anualizada desde el inicio: ${pct(r.annualized_twr)}` : "Últimos 12 meses (TWR)")}
  </div>
  <div class="grid g-main" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>Evolución del patrimonio</h2><div class="right">
      <div class="tabs" id="h-range"><button data-d="30">1M</button><button data-d="182">6M</button><button data-d="365">1A</button><button data-d="1825">5A</button><button data-d="0" class="on">Todo</button></div></div></div>
      ${r.partial_history ? '<div class="notice warn small" style="margin-bottom:8px">Algunos tramos usan el coste por falta de precios históricos (sincronización completa en Equipo → Director).</div>' : ""}
      <div class="chart lg" id="hist"></div></div>
    <div class="card"><div class="card-head"><h2>Distribución</h2><div class="right"><a class="btn ghost sm" href="#/cartera">Ver cartera</a></div></div>
      <div class="chart" id="alloc"></div>
      <div class="small muted" style="margin-top:6px">Por tipo: ${d.by_type.map((t) => `${esc({ stock: "acciones", etf: "ETF", fund: "fondos" }[t.label] || t.label)} ${pct(t.weight, 1)}`).join(" · ") || "—"}</div></div>
  </div>
  <div class="grid g3" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>Alertas importantes</h2><div class="right"><a class="btn ghost sm" href="#/riesgos">Riesgos</a></div></div>
      <div class="stack" id="alerts">${d.alerts.length ? d.alerts.slice(0, 6).map((a) => `<div class="alert-item ${esc(a.level)}"><div><div class="small">${esc(a.message)}</div>
        <div class="meta">${esc(a.kind)} · ${dt(a.created_at, true)} <button class="btn ghost sm" data-read="${a.id}">Marcar leída</button></div></div></div>`).join("") : emptyState("Sin alertas activas", "")}</div></div>
    <div class="card"><div class="card-head"><h2>Operaciones pendientes</h2><div class="right"><a class="btn ghost sm" href="#/operaciones">Gestionar</a></div></div>
      ${d.pending_orders.length ? `<div class="list">${d.pending_orders.map((o) => `<a class="list-item" href="#/operaciones">${logo(o.ticker)}<div style="flex:1"><b>${SIDE[o.side]} ${qty(o.quantity)} ${esc(o.ticker)}</b>
        <div class="meta">${eur(o.est_total_eur)} · ${dt(o.created_at, true)}</div></div><span class="badge amber">Autorizar</span></a>`).join("")}</div>` : emptyState("Nada pendiente de autorización", "Las órdenes preparadas aparecerán aquí.")}</div>
    <div class="card"><div class="card-head"><h2>Principales noticias</h2><div class="right"><a class="btn ghost sm" href="#/noticias">Centro de noticias</a></div></div>
      ${d.news.length ? `<div class="list">${d.news.slice(0, 6).map((n) => `<div class="list-item"><div><a class="news-title" href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>
        <div class="meta">${esc(n.source || "")} · ${dt(n.published, true)} ${n.tickers.map((t) => `<span class="badge">${esc(t)}</span>`).join("")}
        <span class="badge ${n.impact === "posible positivo" ? "green" : n.impact === "posible negativo" ? "red" : ""}" title="Estimación automática, no confirmada">${esc(n.impact)}</span></div></div></div>`).join("")}</div>` : emptyState("Sin noticias todavía", "Se cargan al sincronizar.")}</div>
  </div>
  ${d.positions.length ? `<div class="card" style="margin-top:16px"><div class="card-head"><h2>Principales posiciones</h2><div class="right"><a class="btn ghost sm" href="#/cartera">Tabla completa</a></div></div>
    <div class="table-wrap"><table class="t"><thead><tr><th>Activo</th><th class="num">Valor</th><th class="num">P/G</th><th class="num">Día</th><th class="num">Peso</th></tr></thead><tbody>
    ${d.positions.map((p) => `<tr class="click" data-t="${esc(p.ticker)}"><td><div class="asset-cell">${logo(p.ticker, p.name)}<div><div class="nm">${esc(p.name)}</div><div class="xs muted ticker">${esc(p.ticker)}</div></div></div></td>
      <td class="num">${eur(p.market_value_eur)}</td><td class="num ${cls(p.pnl_eur)}">${eur(p.pnl_eur)}<div class="xs">${pct(p.pnl_pct, 2, true)}</div></td>
      <td class="num ${cls(p.day_change_pct)}">${pct(p.day_change_pct, 2, true)}</td><td class="num">${pct(p.weight, 1)}</td></tr>`).join("")}</tbody></table></div></div>` : ""}`;

  view.querySelectorAll("tr[data-t]").forEach((tr) => tr.onclick = () => location.hash = "#/activo/" + encodeURIComponent(tr.dataset.t));
  view.querySelectorAll("[data-read]").forEach((b) => b.onclick = async () => { await api(`/alerts/${b.dataset.read}/read`, { method: "POST" }); b.closest(".alert-item").remove(); });
  const bud = view.querySelector("#bud");
  bud.onsubmit = (e) => { e.preventDefault(); busy(bud.querySelector("button"), async () => {
    const r = await api("/budget", { method: "POST", body: { amount_eur: +bud.amount.value, date: bud.date.value, note: bud.note.value } });
    toast(`Presupuesto registrado. Total: ${eur(r.budget_eur, 0)} · efectivo disponible: ${eur(r.cash_eur, 0)}`);
    window.dispatchEvent(new HashChangeEvent("hashchange")); }).catch(() => {}); };
  if (d.allocation.length) donut(view.querySelector("#alloc"), d.allocation); else view.querySelector("#alloc").innerHTML = emptyState("Sin posiciones", "");
  const h = d.history;
  if (!h.length) { view.querySelector("#hist").innerHTML = emptyState("Sin historial", "Registra movimientos para ver la evolución."); return; }
  const c = chart(view.querySelector("#hist"), {
    grid: { left: 8, right: 12, top: 36, bottom: 54, containLabel: true },
    legend: { top: 0, left: 0, textStyle: { color: cssVar("--text-2"), fontSize: 11.5 }, icon: "roundRect", itemWidth: 12, itemHeight: 3 },
    tooltip: { trigger: "axis", valueFormatter: (v) => eur(v) },
    xAxis: { type: "time", ...axis({ splitLine: { show: false } }) },
    yAxis: { type: "value", scale: true, ...axis({ axisLabel: { color: cssVar("--chart-axis"), fontSize: 11, formatter: (v) => (v / 1000).toLocaleString("es-ES") + " k" } }) },
    dataZoom: [{ type: "inside" }, { type: "slider", height: 22, bottom: 6, borderColor: cssVar("--border"), backgroundColor: cssVar("--surface-2"),
      fillerColor: cssVar("--accent-soft"), dataBackground: { lineStyle: { color: cssVar("--border-2") }, areaStyle: { color: cssVar("--surface-3") } }, handleStyle: { color: cssVar("--accent") }, textStyle: { color: cssVar("--muted") } }],
    series: [
      { name: "Patrimonio", type: "line", showSymbol: false, smooth: 0.15, data: h.map((x) => [x.date, +x.total_eur.toFixed(2)]), lineStyle: { width: 2, color: cssVar("--accent") }, itemStyle: { color: cssVar("--accent") },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: cssVar("--accent-soft") }, { offset: 1, color: "rgba(0,0,0,0)" }]) } },
      { name: "Aportado neto", type: "line", step: "end", showSymbol: false, data: h.map((x) => [x.date, +x.contributed_eur.toFixed(2)]), lineStyle: { width: 1.5, type: "dashed", color: cssVar("--muted") }, itemStyle: { color: cssVar("--muted") } },
      { name: "Coste invertido", type: "line", step: "end", showSymbol: false, data: h.map((x) => [x.date, +x.cost_eur.toFixed(2)]), lineStyle: { width: 1.2, color: cssVar("--text-2"), opacity: .55 }, itemStyle: { color: cssVar("--text-2") } },
    ] });
  view.querySelectorAll("#h-range button").forEach((b) => b.onclick = () => {
    view.querySelectorAll("#h-range button").forEach((x) => x.classList.toggle("on", x === b));
    const days = +b.dataset.d; const end = new Date(h[h.length - 1].date).getTime();
    c.dispatchAction({ type: "dataZoom", startValue: days ? end - days * 864e5 : new Date(h[0].date).getTime(), endValue: end });
  });
}
