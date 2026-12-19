import { api, esc, eur, pct, num, chart, axis, cssVar, donut, emptyState, busy, toast } from "../core.js";

export default async function (view, _arg, alive) {
  const [r, tax] = await Promise.all([api("/risk"), api("/tax")]);
  if (!alive()) return;
  const L = r.limits;
  view.innerHTML = `<div class="page-head"><div><h1>Gestión de riesgos</h1><div class="sub">${esc(r.method)}</div></div>
    <div class="actions"><button class="btn primary" id="run">Ejecutar agente de riesgos</button></div></div>
  <div class="grid g4">
    <div class="card kpi"><div class="label">Volatilidad anual de la cartera</div><div class="value">${pct(r.portfolio_volatility, 1)}</div><div class="hint">Rendimientos diarios, último año</div></div>
    <div class="card kpi"><div class="label">Pérdida mensual VaR 95 %</div><div class="value neg">${eur(r.var95_month_eur, 0)}</div><div class="hint">1 de cada 20 meses podría perderse más (aprox.)</div></div>
    <div class="card kpi"><div class="label">Coste anual (TER ponderado)</div><div class="value">${pct(r.weighted_ter)}</div><div class="hint">Comisiones pagadas: ${pct(r.fees_paid_ratio)} de lo aportado</div></div>
    <div class="card kpi"><div class="label">Exposición no EUR</div><div class="value">${pct(r.by_currency.filter((c) => c.label !== "EUR").reduce((a, c) => a + c.weight, 0), 1)}</div><div class="hint">Riesgo de divisa</div></div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>Incidencias detectadas</h2></div>
      <div class="stack">${r.findings.length ? r.findings.map((f) => `<div class="alert-item ${esc(f.level)}"><div><div class="small">${esc(f.message)}</div><div class="meta">${esc(f.kind)} · nivel ${esc(f.level)}</div></div></div>`).join("") : emptyState("Sin incidencias", "La cartera está dentro de los límites configurados.")}</div></div>
    <div class="card"><div class="card-head"><h2>Escenarios de crisis</h2><span class="sim-tag">HIPOTÉTICO</span></div><div class="chart sm" id="stress"></div>
      <div class="xs muted">Caídas aproximadas inspiradas en episodios históricos aplicadas por sector/tipo de activo. No son predicciones.</div></div>
  </div>
  <div class="grid g3" style="margin-top:16px">
    <div class="card"><div class="card-head"><h3>Exposición sectorial</h3></div><div class="chart sm" id="sec"></div></div>
    <div class="card"><div class="card-head"><h3>Exposición por país</h3></div><div class="chart sm" id="cty"></div></div>
    <div class="card"><div class="card-head"><h3>Exposición por divisa</h3></div><div class="chart sm" id="ccy"></div></div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>Correlación entre activos</h2></div>${r.correlation.tickers.length > 1 ? '<div class="chart" id="corr"></div>' : emptyState("Datos insuficientes", "Se necesitan precios históricos de al menos 2 posiciones.")}
      ${Object.keys(r.volatility).length ? `<div class="row small" style="margin-top:8px">Volatilidad anual: ${Object.entries(r.volatility).map(([t, v]) => `<span class="badge">${esc(t)} ${pct(v, 0)}</span>`).join("")}</div>` : ""}</div>
    <div class="card"><div class="card-head"><h2>Control de límites</h2></div>
      <form id="lim" class="form-grid" style="grid-template-columns:1fr 1fr">
        <label class="f">Máx. por empresa (% patrimonio)<input name="max_position_pct" type="number" step="1" value="${+(L.max_position_pct * 100).toFixed(2)}"></label>
        <label class="f">Máx. por ETF/fondo (%)<input name="max_etf_position_pct" type="number" step="1" value="${L.max_etf_position_pct * 100}"></label>
        <label class="f">Máx. por sector (%)<input name="max_sector_pct" type="number" step="1" value="${L.max_sector_pct * 100}"></label>
        <label class="f">Máx. por país (%)<input name="max_country_pct" type="number" step="1" value="${L.max_country_pct * 100}"></label>
        <label class="f">Máx. divisa no EUR (%)<input name="max_currency_non_eur_pct" type="number" step="1" value="${L.max_currency_non_eur_pct * 100}"></label>
        <label class="f">Máx. por orden (€)<input name="max_order_eur" type="number" step="100" value="${L.max_order_eur}"></label>
        <label class="f">Máx. órdenes al día (€)<input name="max_daily_orders_eur" type="number" step="100" value="${L.max_daily_orders_eur}"></label>
        <label class="f">Efectivo mínimo (€)<input name="min_cash_eur" type="number" step="50" value="${L.min_cash_eur}"></label>
        <label class="f">Máx. parte satélite (% patrimonio)<input name="max_satellite_pct" type="number" min="0" max="100" step="1" value="${+(L.max_satellite_pct * 100).toFixed(2)}"><span class="help">Ideas concretas: acciones y ETF sectoriales. ${r.core_satellite ? "Ahora " + pct(r.core_satellite.satellite_pct, 1) + "; " + esc(r.core_satellite.policy.source) + "." : ""}</span></label>
        <label class="f">Máx. por idea satélite (%)<input name="max_satellite_position_pct" type="number" min="0" max="100" step="0.5" value="${+(L.max_satellite_position_pct * 100).toFixed(2)}"><span class="help">Peso máximo de cada idea sobre el patrimonio.</span></label>
        <div><button class="btn primary">Guardar límites</button></div></form>
      <div class="xs muted" style="margin-top:8px">Las órdenes que superen el efectivo, el límite por orden, el diario o, en compras, el peso máximo por posición o por sector (sobre el patrimonio) se bloquean. Solo se permiten acciones, ETF y fondos al contado. El reparto entre núcleo y satélite se ve en <a class="link" href="#/estrategia">Estrategia</a>.</div></div>
  </div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Fiscalidad española estimada · ${tax.year}</h2><span class="badge amber">Orientativo</span></div>
    <div class="grid g4"><div class="kpi"><div class="label">Ganancias realizadas</div><div class="value pos">${eur(tax.realized_gains_eur)}</div></div>
      <div class="kpi"><div class="label">Pérdidas realizadas</div><div class="value neg">${eur(tax.realized_losses_eur)}</div></div>
      <div class="kpi"><div class="label">Dividendos e intereses</div><div class="value">${eur(tax.dividends_eur)}</div></div>
      <div class="kpi"><div class="label">IRPF base del ahorro estimado</div><div class="value">${eur(tax.estimated_tax_eur)}</div><div class="hint">Base ${eur(tax.taxable_base_eur)} · tramos 19-30 %</div></div></div>
    ${tax.loss_offset_eur > 0.005 ? `<div class="notice small" style="margin-top:12px">Pérdidas del año compensadas con dividendos e intereses: <b>${eur(tax.loss_offset_eur)}</b> (máximo el 25 %).</div>` : ""}
    ${tax.carry_used_eur > 0.005 ? `<div class="notice small" style="margin-top:12px">Pérdidas de años anteriores compensadas este año: <b>${eur(tax.carry_used_eur)}</b>.</div>` : ""}
    ${tax.expired_losses_eur > 0.005 ? `<div class="notice warn small" style="margin-top:12px">Pérdidas caducadas (más de cuatro años): <b>${eur(tax.expired_losses_eur)}</b>.</div>` : ""}
    ${tax.pending_losses_eur > 0.005 ? `<div class="notice small" style="margin-top:12px">Quedan <b>${eur(tax.pending_losses_eur)}</b> de pérdidas pendientes: ${tax.pending_losses_by_year.map((p) => `${eur(p.amount_eur)} de ${p.year} (hasta ${p.last_year})`).join("; ")}.</div>` : ""}
    <form id="prior" class="row small" style="margin-top:12px;flex-wrap:wrap;gap:8px;align-items:flex-end"><span class="muted" style="flex-basis:100%">Pérdidas pendientes de compensar de declaraciones anteriores, por año de origen. Indica solo las que NO salgan de operaciones registradas aquí (las de la plataforma ya se arrastran solas):</span>
      ${[1, 2, 3, 4].map((k) => tax.year - k).map((y) => `<label class="f" style="max-width:130px">${y}<input name="${y}" type="number" min="0" step="0.01" value="${(tax.prior_losses_eur || {})[y] ?? ""}"></label>`).join("")}
      <button class="btn">Guardar</button></form>
    ${tax.two_month_rule_warnings.length ? `<div class="notice warn small" style="margin-top:12px"><b>Regla de los dos meses:</b> ${tax.two_month_rule_warnings.map((w) => `${esc(w.ticker)} (${eur(w.loss_eur)} el ${esc(w.date)}, recompras ${esc(w.rebuy_dates.join(", "))})`).join("; ")}</div>` : ""}
    <ul class="xs muted" style="margin-top:12px">${tax.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></div>`;
  view.querySelector("#run").onclick = (e) => busy(e.currentTarget, async () => { const x = await api("/agents/riesgos/run", { method: "POST" }); toast(`${x.findings.length} incidencias; alertas actualizadas`); window.dispatchEvent(new HashChangeEvent("hashchange")); });
  view.querySelector("#prior").onsubmit = (e) => { e.preventDefault(); busy(e.submitter, async () => {
    const b = {}; for (const el of e.target.elements) if (el.name && el.value !== "") b[el.name] = +el.value;
    await api("/tax/prior-losses", { method: "PUT", body: b }); toast("Pérdidas anteriores guardadas"); window.dispatchEvent(new HashChangeEvent("hashchange")); }); };
  view.querySelector("#lim").onsubmit = (e) => { e.preventDefault(); busy(e.submitter, async () => {
    const f = e.target, b = {}; for (const el of f.elements) if (el.name) b[el.name] = el.name.endsWith("_pct") ? +el.value / 100 : +el.value;
    await api("/risk/limits", { method: "PUT", body: b }); toast("Límites guardados"); window.dispatchEvent(new HashChangeEvent("hashchange")); }); };
  chart(view.querySelector("#stress"), { grid: { left: 8, right: 16, top: 8, bottom: 8, containLabel: true }, tooltip: { trigger: "axis", valueFormatter: (v) => eur(v, 0) },
    xAxis: { type: "value", ...axis({ axisLabel: { color: cssVar("--chart-axis"), formatter: (v) => (v / 1000).toLocaleString("es-ES") + "k" } }) },
    yAxis: { type: "category", data: r.stress.map((s) => s.scenario.replace(/ \(aprox\.\)/, "")), ...axis({ axisLabel: { color: cssVar("--text-2"), fontSize: 10.5, width: 150, overflow: "truncate" } }) },
    series: [{ type: "bar", data: r.stress.map((s) => Math.round(s.loss_eur)), itemStyle: { color: cssVar("--neg"), borderRadius: [0, 3, 3, 0] }, barWidth: 14 }] });
  for (const [id, key] of [["sec", "by_sector"], ["cty", "by_country"], ["ccy", "by_currency"]]) {
    if (r[key].length) donut(view.querySelector("#" + id), r[key]); else view.querySelector("#" + id).innerHTML = emptyState("Sin datos", "");
  }
  if (r.correlation.tickers.length > 1) {
    const t = r.correlation.tickers, data = [];
    r.correlation.matrix.forEach((row, i) => row.forEach((v, j) => data.push([j, i, v == null ? null : +v.toFixed(2)])));
    chart(view.querySelector("#corr"), { grid: { left: 8, right: 8, top: 8, bottom: 40, containLabel: true }, tooltip: { formatter: (p) => `${esc(t[p.value[1]])} / ${esc(t[p.value[0]])}: ${num(p.value[2], 2)}` },
      xAxis: { type: "category", data: t, ...axis({ splitLine: { show: false } }) }, yAxis: { type: "category", data: t, ...axis({ splitLine: { show: false } }) },
      visualMap: { min: -1, max: 1, calculable: false, orient: "horizontal", left: "center", bottom: 0, itemHeight: 120, textStyle: { color: cssVar("--muted") },
        inRange: { color: [cssVar("--neg"), cssVar("--surface-3"), cssVar("--accent")] } },
      series: [{ type: "heatmap", data, label: { show: t.length <= 8, color: cssVar("--text"), fontSize: 10 } }] });
  }
}
