import { api, esc, eur, pct, cls, num, qty, money, big, logo, chart, axis, cssVar, dt, md, busy, toast, emptyState, TYPE, SIDE } from "../core.js";

const PERIODS = [["1d", "1D"], ["1w", "1S"], ["1m", "1M"], ["6m", "6M"], ["1y", "1A"], ["5y", "5A"], ["max", "Máx."]];

export default async function (view, ticker, alive) {
  const d = await api("/asset/" + encodeURIComponent(ticker));
  if (!alive()) return;
  const i = d.instrument, q = d.quote, p = d.position, f = d.fundamentals, pr = d.profile;
  const chg = q && q.prev_close ? q.price / q.prev_close - 1 : null;
  const unit = f.available ? f.unit : "";
  view.innerHTML = `
  <div class="page-head">
    <div class="row" style="gap:14px">${logo(i.ticker, i.name, "lg")}<div><h1>${esc(i.name || i.ticker)}</h1>
      <div class="sub"><span class="ticker">${esc(i.ticker)}</span> · ${esc(TYPE[i.type] || i.type)} · ${esc(i.sector || "Sin sector")} · ${esc(i.country || "")}${i.isin ? " · ISIN " + esc(i.isin) : ""}${i.ter ? " · TER " + pct(i.ter) : ""}</div></div></div>
    <div class="actions">
      <button class="btn" id="refresh">Actualizar datos</button>
      <button class="btn" id="watch">${d.in_watchlist ? "Quitar de investigación" : "Añadir a investigación"}</button>
      <a class="btn primary" href="#/operaciones?ticker=${encodeURIComponent(i.ticker)}">Preparar orden</a></div></div>
  <div class="grid g-main">
    <div class="card">
      <div class="row" style="align-items:flex-end;margin-bottom:8px">
        <div><div class="muted small">Cotización actual</div><div style="font-size:28px;font-weight:650;letter-spacing:-.03em" class="num">${q ? money(q.price, q.currency) : "n/d"}</div>
          <div class="small"><span class="${cls(chg)}">${pct(chg, 2, true)}</span> última sesión · <span class="muted">${q ? `${esc(q.source)} · ${dt(q.ts, true)}` : "sin cotización: pulsa Actualizar datos"}</span>
          ${q && q.check_price ? ` · <span class="muted" title="Precio de contraste">contraste ${esc(q.check_source)}: ${num(q.check_price)} (${pct(q.check_diff_pct)})</span>` : ""}</div></div>
        <div class="tabs" id="periods" style="margin-left:auto">${PERIODS.map(([k, l]) => `<button data-p="${k}" class="${k === "1y" ? "on" : ""}">${l}</button>`).join("")}</div>
      </div>
      <div class="chart lg" id="px"></div>
      <div class="xs muted" id="px-note"></div>
    </div>
    <div class="card"><div class="card-head"><h2>Mi inversión</h2></div>
      ${p ? `<dl class="kv"><dt>Acciones</dt><dd>${qty(p.quantity)}</dd><dt>Precio medio</dt><dd>${money(p.avg_price, p.currency)}</dd>
        <dt>Capital invertido</dt><dd>${eur(p.cost_eur)}</dd><dt>Valor actual</dt><dd>${eur(p.market_value_eur)}</dd>
        <dt>Rentabilidad</dt><dd class="${cls(p.pnl_eur)}">${eur(p.pnl_eur)} (${pct(p.pnl_pct, 2, true)})</dd><dt>Peso en cartera</dt><dd>${pct(p.weight, 1)}</dd>
        <dt>Primera compra</dt><dd>${dt(p.first_buy)}</dd></dl>` : emptyState("No tienes posición", "Este activo está en investigación.")}
      ${d.realized.length ? `<div class="sep"></div><div class="small muted">P/G realizada: <b class="${cls(d.realized.reduce((a, r) => a + r.gain_eur, 0))}">${eur(d.realized.reduce((a, r) => a + r.gain_eur, 0))}</b></div>` : ""}
      ${d.transactions.length ? `<div class="sep"></div><h4>Operaciones</h4><div class="table-wrap"><table class="t"><tbody>${d.transactions.slice(-8).reverse().map((t) =>
        `<tr><td>${dt(t.date)}</td><td><span class="badge ${t.side === "buy" ? "green" : "red"}">${SIDE[t.side]}</span></td><td class="num">${qty(t.quantity)}</td><td class="num">${money(t.price, t.currency)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    </div>
  </div>
  <div class="card" style="margin-top:16px" id="tech-card"><div class="card-head"><h2>Análisis técnico y riesgo/rentabilidad</h2><div class="right"><span class="badge">Corto · medio · largo plazo</span></div></div>
    <div id="tech-box"><div class="skeleton" style="height:120px"></div></div></div>
  <div class="card" style="margin-top:16px" id="plan-card"><div class="card-head"><h2>Cuánto comprar, stop y objetivo</h2><div class="right"><span class="sim-tag">PROPUESTA</span></div></div>
    <div id="plan-box"><div class="skeleton" style="height:120px"></div></div></div>
  ${pr ? `<div class="card" style="margin-top:16px"><div class="card-head"><h2>Negocio, ventajas competitivas y riesgos</h2><div class="right"><span class="badge amber" title="${esc(pr.seed_note)}">Cualitativo · verificar</span></div></div>
    <div class="grid g3"><div><h4>Descripción</h4><p class="small">${esc(pr.description)}</p></div><div><h4>Ventaja competitiva</h4><p class="small">${esc(pr.moat)}</p><h4>Calidad del modelo</h4><p class="small">${esc(pr.quality)}</p></div>
    <div><h4>Riesgos</h4><ul class="small">${pr.risks.map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div></div>
    <div class="xs muted">${esc(pr.seed_note)} Fuente primaria: <a class="link" href="${esc(pr.ir)}" target="_blank" rel="noopener noreferrer">relaciones con inversores</a>.</div></div>` : ""}
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>Datos fundamentales</h2><div class="right">${f.available ? `<span class="badge">${esc(f.source_label)}</span>` : ""}</div></div>
      ${f.available ? fundHtml(f) : emptyState("Sin datos fundamentales", f.reason || "")}</div>
    <div class="card"><div class="card-head"><h2>Valoración y escenarios a 10 años</h2></div>${valHtml(f)}</div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>Resultados empresariales</h2></div>${f.available ? '<div class="chart" id="fund-chart"></div>' : ""}
      ${d.filings.length ? `<h4 style="margin-top:8px">Documentos regulatorios (SEC EDGAR)</h4><div class="list">${d.filings.slice(0, 8).map((x) =>
        `<div class="list-item"><span class="badge">${esc(x.form)}</span><div style="flex:1"><a class="news-title" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.description || x.form)}</a>
        <div class="meta">Presentado ${dt(x.filed)}${x.period ? " · periodo " + dt(x.period) : ""}</div></div></div>`).join("")}</div>` : (f.available ? "" : emptyState("Sin documentos", "Disponibles para emisores registrados en la SEC."))}</div>
    <div class="card"><div class="card-head"><h2>Historial de dividendos</h2></div>
      ${d.dividends.length ? `<div class="chart sm" id="div-chart"></div><div class="xs muted">Fuente: ${esc(d.dividends[0].source)} · importes por acción en ${esc(d.dividends[0].currency || "")}</div>` : emptyState("Sin dividendos registrados", "No reparte dividendos o aún no se ha descargado el histórico.")}</div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>Análisis de Claude</h2><div class="right"><button class="btn sm primary" id="ai">Generar análisis actualizado</button></div></div>
      <div id="ai-box">${aiHtml(d.research)}</div></div>
    <div class="card"><div class="card-head"><h2>Noticias recientes</h2></div>
      ${d.news.length ? `<div class="list">${d.news.slice(0, 10).map((n) => `<div class="list-item"><div><a class="news-title" href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>
        <div class="meta">${esc(n.source || "")} · ${dt(n.published, true)} <span class="badge ${n.impact === "posible positivo" ? "green" : n.impact === "posible negativo" ? "red" : ""}" title="${esc(n.impact_note || "")}">${esc(n.impact)}</span></div></div></div>`).join("")}</div>` : emptyState("Sin noticias asociadas", "")}</div>
  </div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Comparación con competidores</h2><div class="right"><span class="small muted">Mismo sector/industria dentro de tu universo</span></div></div>
    ${d.peers.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>Empresa</th><th class="num">Capitalización</th><th class="num">PER</th><th class="num">Rent. FCF</th><th class="num">Margen op.</th><th class="num">ROE</th><th class="num">Crec. ingresos 5a</th><th class="num">Rent. dividendo</th></tr></thead><tbody>
      ${[{ ticker: i.ticker, name: i.name, ratios: f.available ? f.ratios : null, valuation: f.available ? f.valuation : null, self: true }, ...d.peers].map((x) => `<tr class="click" data-t="${esc(x.ticker)}" ${x.self ? 'style="background:var(--accent-soft)"' : ""}>
        <td><div class="asset-cell">${logo(x.ticker, x.name)}<div><div class="nm">${esc(x.name || x.ticker)}</div><div class="xs muted ticker">${esc(x.ticker)}</div></div></div></td>
        <td class="num">${x.valuation && x.valuation.market_cap_eur ? big(x.valuation.market_cap_eur, "€") : "n/d"}</td><td class="num">${x.valuation ? num(x.valuation.pe, 1) : "n/d"}</td>
        <td class="num">${x.valuation ? pct(x.valuation.fcf_yield) : "n/d"}</td><td class="num">${x.ratios ? pct(x.ratios.operating_margin, 1) : "n/d"}</td><td class="num">${x.ratios ? pct(x.ratios.roe, 1) : "n/d"}</td>
        <td class="num">${x.ratios ? pct(x.ratios.revenue_cagr_5y, 1) : "n/d"}</td><td class="num">${x.valuation ? pct(x.valuation.dividend_yield) : "n/d"}</td></tr>`).join("")}</tbody></table></div>` : emptyState("Sin competidores en el universo", "Añade empresas del mismo sector en Oportunidades.")}</div>`;

  view.querySelectorAll("tr[data-t]").forEach((tr) => tr.onclick = () => location.hash = "#/activo/" + encodeURIComponent(tr.dataset.t));
  view.querySelector("#refresh").onclick = (e) => busy(e.currentTarget, async () => {
    const r = await api(`/asset/${encodeURIComponent(i.ticker)}/refresh`, { method: "POST" });
    const errs = Object.entries(r).filter(([, v]) => !v.ok).map(([k, v]) => `${k}: ${v.error}`);
    toast(errs.length ? "Actualizado con incidencias — " + errs.join(" | ") : "Datos actualizados", !!errs.length);
    location.hash = "#/activo/" + encodeURIComponent(i.ticker); window.dispatchEvent(new HashChangeEvent("hashchange")); });
  view.querySelector("#watch").onclick = (e) => busy(e.currentTarget, async () => {
    if (d.in_watchlist) await api("/watchlist/" + encodeURIComponent(i.ticker), { method: "DELETE" }); else await api("/watchlist", { method: "POST", body: { ticker: i.ticker } });
    toast(d.in_watchlist ? "Quitado de investigación" : "Añadido a investigación"); window.dispatchEvent(new HashChangeEvent("hashchange")); });
  view.querySelector("#ai").onclick = (e) => busy(e.currentTarget, async () => {
    view.querySelector("#ai-box").innerHTML = '<div class="typing"><span></span><span></span><span></span></div> <span class="small muted">Claude está analizando (puede tardar 1-3 min)…</span>';
    try { const r = await api(`/asset/${encodeURIComponent(i.ticker)}/analysis`, { method: "POST" });
      view.querySelector("#ai-box").innerHTML = `<div class="meta" style="margin-bottom:8px">${esc(r.provider)} · ${new Date().toLocaleString("es-ES")}</div><div class="md">${md(r.text)}</div>`;
    } catch (err) { view.querySelector("#ai-box").innerHTML = `<div class="notice warn">${esc(err.message)}</div>${aiHtml(d.research)}`; throw err; } });

  // gráfico de precios con compras/ventas
  let pxChart;
  const loadChart = async (period) => {
    const c = await api(`/asset/${encodeURIComponent(i.ticker)}/chart?period=${period}`);
    const el = view.querySelector("#px");
    if (!c.points.length) { el.innerHTML = emptyState("Sin datos de precio", c.error || ""); return; }
    const pts = c.points.map(([t, v]) => [t, v]);
    const t0 = new Date(pts[0][0]).getTime();
    const marks = period === "1d" ? [] : d.transactions.filter((t) => new Date(t.date).getTime() >= t0).map((t) => ({
      coord: [t.date, t.price], value: (t.side === "buy" ? "C " : "V ") + qty(t.quantity), symbol: "pin", symbolSize: 34,
      itemStyle: { color: t.side === "buy" ? cssVar("--accent") : cssVar("--neg") }, label: { fontSize: 9, color: "#fff", formatter: t.side === "buy" ? "C" : "V" } }));
    const up = pts[pts.length - 1][1] >= pts[0][1];
    const col = up ? cssVar("--accent") : cssVar("--neg");
    const opt = { grid: { left: 8, right: 12, top: 14, bottom: 54, containLabel: true }, tooltip: { trigger: "axis", valueFormatter: (v) => money(v, c.currency) },
      xAxis: { type: "time", ...axis({ splitLine: { show: false } }) }, yAxis: { type: "value", scale: true, ...axis() },
      dataZoom: [{ type: "inside" }, { type: "slider", height: 22, bottom: 6, borderColor: cssVar("--border"), backgroundColor: cssVar("--surface-2"), fillerColor: cssVar("--accent-soft"),
        handleStyle: { color: cssVar("--accent") }, textStyle: { color: cssVar("--muted") }, dataBackground: { lineStyle: { color: cssVar("--border-2") }, areaStyle: { color: cssVar("--surface-3") } } }],
      series: [{ type: "line", name: i.ticker, showSymbol: false, data: pts, lineStyle: { width: 1.8, color: col }, itemStyle: { color: col },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: up ? cssVar("--accent-soft") : cssVar("--neg-soft") }, { offset: 1, color: "rgba(0,0,0,0)" }]) },
        markPoint: { data: marks, animation: true } }] };
    if (pxChart) { pxChart.setOption(opt, true); } else pxChart = chart(el, opt);
    view.querySelector("#px-note").textContent = `Fuente: ${c.source}${c.live ? "" : " (sin conexión: datos guardados)"} · ${marks.length ? "C = compra, V = venta (precio de ejecución). " : ""}Rueda o pellizco para ampliar; arrastra para desplazar.`;
  };
  view.querySelectorAll("#periods button").forEach((b) => b.onclick = () => { view.querySelectorAll("#periods button").forEach((x) => x.classList.toggle("on", x === b)); loadChart(b.dataset.p); });
  loadChart("1y").catch((e) => view.querySelector("#px").innerHTML = emptyState("No se pudo cargar el gráfico", e.message));
  api(`/asset/${encodeURIComponent(i.ticker)}/technical`).then((tc) => { if (alive()) techRender(view.querySelector("#tech-box"), tc, q ? q.currency : ""); })
    .catch((e) => view.querySelector("#tech-box").innerHTML = emptyState("No se pudo calcular", e.message));
  api(`/asset/${encodeURIComponent(i.ticker)}/plan`).then((pl) => { if (alive()) planRender(view.querySelector("#plan-box"), pl); })
    .catch((e) => view.querySelector("#plan-box").innerHTML = emptyState("No se pudo calcular la propuesta", e.message));

  if (f.available) {
    const rows = f.table.slice(-10);
    chart(view.querySelector("#fund-chart"), { grid: { left: 8, right: 8, top: 34, bottom: 8, containLabel: true }, legend: { top: 0, textStyle: { color: cssVar("--text-2"), fontSize: 11 } },
      tooltip: { trigger: "axis", valueFormatter: (v) => big(v, unit) }, xAxis: { type: "category", data: rows.map((r) => r.period_end.slice(0, 4)), ...axis({ splitLine: { show: false } }) },
      yAxis: { type: "value", ...axis({ axisLabel: { color: cssVar("--chart-axis"), fontSize: 10, formatter: (v) => big(v) } }) },
      series: [{ name: "Ingresos", type: "bar", data: rows.map((r) => r.revenue), itemStyle: { color: cssVar("--border-2"), borderRadius: [3, 3, 0, 0] } },
        { name: "Beneficio neto", type: "bar", data: rows.map((r) => r.net_income), itemStyle: { color: cssVar("--accent"), borderRadius: [3, 3, 0, 0] } },
        { name: "Flujo de caja libre", type: "line", data: rows.map((r) => r.fcf), lineStyle: { color: cssVar("--text-2") }, itemStyle: { color: cssVar("--text-2") } }] });
  }
  if (d.dividends.length) {
    const dv = [...d.dividends].reverse();
    chart(view.querySelector("#div-chart"), { grid: { left: 8, right: 8, top: 10, bottom: 8, containLabel: true }, tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: dv.map((x) => x.date), ...axis({ splitLine: { show: false } }) }, yAxis: { type: "value", ...axis() },
      series: [{ type: "bar", data: dv.map((x) => x.amount), itemStyle: { color: cssVar("--accent"), borderRadius: [2, 2, 0, 0] } }] });
  }
}

function fundHtml(f) {
  const r = f.ratios, rows = f.table.slice(-5);
  const line = (label, key, fmt) => `<tr><td class="muted">${label}</td>${rows.map((x) => `<td class="num">${fmt(x[key])}</td>`).join("")}</tr>`;
  const b = (v) => big(v), pc = (v) => pct(v, 1);
  return `<div class="row" style="gap:6px;margin-bottom:12px">
    ${[["Crec. ingresos 3a", r.revenue_cagr_3y], ["5a", r.revenue_cagr_5y], ["10a", r.revenue_cagr_10y], ["Margen neto", r.net_margin], ["Margen op.", r.operating_margin], ["Margen FCF", r.fcf_margin], ["ROE", r.roe]]
      .map(([l, v]) => `<span class="badge ${v == null ? "" : v > 0 ? "green" : "red"}">${l}: ${pct(v, 1)}</span>`).join("")}
    <span class="badge">Deuda/patrimonio: ${num(r.debt_to_equity, 2)}</span><span class="badge">Caja neta: ${big(r.net_cash, f.unit)}</span></div>
  <div class="table-wrap"><table class="t"><thead><tr><th>${esc(f.unit)} · ejercicio</th>${rows.map((x) => `<th class="num">${esc(x.period_end.slice(0, 7))}</th>`).join("")}</tr></thead><tbody>
    ${line("Ingresos", "revenue", b)}${line("Beneficio operativo", "operating_income", b)}${line("Beneficio neto", "net_income", b)}${line("BPA diluido", "eps_diluted", (v) => num(v))}
    ${line("Flujo de caja operativo", "ocf", b)}${line("Inversión (capex)", "capex", b)}${line("Flujo de caja libre", "fcf", b)}${line("Caja", "cash", b)}${line("Deuda a largo plazo", "long_term_debt", b)}
    ${line("Patrimonio neto", "equity", b)}${line("Margen neto", "net_margin", pc)}${line("ROE", "roe", pc)}${line("I+D", "rnd", b)}</tbody></table></div>
  <div class="xs muted" style="margin-top:8px">Fuente: SEC EDGAR (XBRL, cuentas anuales 10-K/20-F). Último documento presentado: ${dt(f.last_filed)}. Incertidumbre: baja (datos auditados), salvo conceptos no reportados (n/d).</div>`;
}

function valHtml(f) {
  if (!f.available) return emptyState("Sin valoración", "Requiere datos fundamentales y cotización.");
  const v = f.valuation;
  if (!v || !v.available) return emptyState("Valoración no disponible", (v && v.reason) || "");
  const s = v.scenarios;
  const stale = v.stale_fundamentals ? `<div class="notice warn small" style="margin-bottom:8px">Los últimos estados financieros disponibles en SEC EDGAR son del ejercicio cerrado el ${esc(v.fiscal_period_end)}: los ratios pueden estar desfasados respecto al precio actual.</div>` : "";
  return `${stale}<div class="xs muted" style="margin-bottom:6px">Estados financieros: ejercicio cerrado el ${esc(v.fiscal_period_end || "n/d")} · precio de ${dt(v.as_of, true)}</div><dl class="kv"><dt>Capitalización</dt><dd>${big(v.market_cap_eur, "€")}</dd><dt>PER (beneficio último ejercicio)</dt><dd>${num(v.pe, 1)}</dd>
    <dt>Rentabilidad por flujo de caja libre</dt><dd>${pct(v.fcf_yield)}</dd><dt>Precio / ventas</dt><dd>${num(v.ps, 2)}</dd><dt>Rentabilidad por dividendo</dt><dd>${pct(v.dividend_yield)}</dd>
    ${v.adr_ratio !== 1 ? `<dt>Ratio ADR</dt><dd>1 ADR = ${num(v.adr_ratio, 0)} acciones</dd>` : ""}
    ${v.split_factor && v.split_factor !== 1 ? `<dt>Ajuste por split</dt><dd title="El número de acciones del último informe anual es anterior al split; se ha multiplicado por este factor">× ${num(v.split_factor, 2)}</dd>` : ""}</dl>
    <div class="sep"></div>
    ${s && s.available ? `<div class="table-wrap"><table class="t"><thead><tr><th>Escenario</th><th class="num">Crec. anual ${esc(s.base_metric)}</th><th class="num">Múltiplo salida</th><th class="num">Rentabilidad anual implícita</th></tr></thead><tbody>
      ${["favorable", "central", "desfavorable"].map((k) => `<tr><td>${k[0].toUpperCase() + k.slice(1)}</td><td class="num">${pct(s.scenarios[k].growth, 1)}</td><td class="num">${num(s.scenarios[k].multiple, 0)}×</td>
      <td class="num ${cls(s.scenarios[k].implied_annual_return)}">${pct(s.scenarios[k].implied_annual_return, 1, true)}</td></tr>`).join("")}</tbody></table></div>
      <div class="xs muted" style="margin-top:8px">${esc(s.method)} Precio de ${dt(v.as_of, true)}. Son hipótesis, no previsiones; no incluyen dividendos ni recompras.</div>` : `<div class="small muted">${esc((s && s.reason) || "")}</div>`}`;
}

function aiHtml(research) {
  const a = research.find((r) => r.kind === "analisis_ia");
  if (!a) return emptyState("Sin análisis todavía", "Pulsa «Generar análisis actualizado». Usa tu Claude Code local (sin coste adicional).");
  return `<div class="meta" style="margin-bottom:8px">Generado ${dt(a.created_at, true)} · fuentes: ${esc(a.sources.join(", "))} · incertidumbre: ${esc(a.uncertainty)}</div><div class="md">${md(a.content)}</div>`;
}


function techRender(box, tc, ccy) {
  if (!tc.available) { box.innerHTML = emptyState("Sin análisis técnico", tc.reason || ""); return; }
  const x = tc.indicators, H = tc.horizons, R = tc.risk || {}, SC = tc.scores || {};
  const ico = { pos: "▲", neg: "▼", neu: "•" };
  const rk = (label, value, hint, c = "") => `<div class="kpi"><div class="label">${label}</div><div class="value ${c}" style="font-size:20px">${value}</div><div class="hint">${hint}</div></div>`;
  const riskHtml = R.available ? `<h4 style="margin-top:14px">Rentabilidad ajustada al riesgo · últimos ${num(R.years, 1)} años en euros${R.dividends_included ? ", con dividendos" : ""}</h4>
    <div class="grid g4" style="margin-top:8px">
      ${rk("Rentabilidad anual", pct(R.ann_return, 1, true), `volatilidad ${pct(R.volatility, 1)}`, cls(R.ann_return))}
      ${rk("Sharpe", num(R.sharpe, 2), `exceso sobre el ${pct(R.risk_free, 1)} sin riesgo por unidad de volatilidad`, cls(R.sharpe))}
      ${rk("Sortino", num(R.sortino, 2), "igual, pero solo cuentan las caídas", cls(R.sortino))}
      ${rk("Caída máxima", pct(R.max_drawdown, 1), `Calmar ${num(R.calmar, 2)} (rentabilidad anual ÷ caída)`, "neg")}
      ${rk("Beta", num(R.beta, 2), R.benchmark ? `frente a ${esc(R.benchmark)}` : "sin índice de referencia sincronizado")}
      ${rk("Correlación con el índice", num(R.corr_benchmark, 2), "1 = se mueve igual; 0 = independiente")}
      ${rk("Correlación con tu cartera", num(R.corr_portfolio, 2), R.corr_portfolio == null ? "sin cartera o sin histórico común" : "cuanto más baja, más diversifica")}
      ${rk("Volatilidad a la baja", pct(R.downside_deviation, 1), "desviación de los días peores que el tipo sin riesgo")}</div>
    ${(R.notes || []).length ? `<div class="notice small" style="margin-top:8px">${R.notes.map(esc).join(" ")}</div>` : ""}
    <div class="xs muted" style="margin-top:6px">${esc(R.note || "")} Tipo sin riesgo: ${esc(R.risk_free_source || "")}.</div>`
    : `<div class="notice small" style="margin-top:14px">Métricas ajustadas al riesgo no disponibles: ${esc(R.reason || "histórico insuficiente (se necesitan unos 6 meses de cierres)")}.</div>`;
  box.innerHTML = `<div class="grid g2">
    <div><div class="chart" id="tech-chart" style="height:260px"></div><div class="chart sm" id="rsi-chart" style="height:110px"></div></div>
    <div><dl class="kv">
      <dt>Media 50 / 200 sesiones</dt><dd>${money(x.sma50, ccy)} / ${money(x.sma200, ccy)}</dd>
      <dt>RSI (14)</dt><dd>${num(x.rsi14, 0)}</dd><dt>MACD / señal</dt><dd>${num(x.macd, 2)} / ${num(x.macd_signal, 2)}</dd>
      <dt>Bandas de Bollinger (20)</dt><dd>${money(x.bb_lower, ccy)} – ${money(x.bb_upper, ccy)}</dd>
      <dt>Soporte / resistencia 60 sesiones</dt><dd>${money(x.support_60d, ccy)} / ${money(x.resistance_60d, ccy)}</dd>
      <dt>Rentabilidad 1M · 3M · 12M</dt><dd><span class="${cls(x.ret_1m)}">${pct(x.ret_1m, 1, true)}</span> · <span class="${cls(x.ret_3m)}">${pct(x.ret_3m, 1, true)}</span> · <span class="${cls(x.ret_12m)}">${pct(x.ret_12m, 1, true)}</span></dd>
      <dt>Volatilidad anual (20 ses. / 1 año)</dt><dd>${pct(x.vol_20d, 1)} / ${pct(x.vol_1y, 1)}</dd>
      <dt>Desde máximo / mínimo 52 sem.</dt><dd><span class="${cls(x.from_high_52w)}">${pct(x.from_high_52w, 1, true)}</span> / <span class="${cls(x.from_low_52w)}">${pct(x.from_low_52w, 1, true)}</span></dd>
      <dt>Caída máxima último año</dt><dd class="neg">${pct(x.max_drawdown_1y, 1)}</dd></dl>
      <h4 style="margin-top:12px">Lectura de los indicadores</h4><ul class="small" style="list-style:none;padding:0">${tc.signals.map((s) => `<li><span class="${s.type === "pos" ? "pos" : s.type === "neg" ? "neg" : "muted"}">${ico[s.type]}</span> ${esc(s.text)}</li>`).join("")}</ul></div></div>
  ${riskHtml}
  <h4 style="margin-top:14px">Riesgo / rentabilidad histórica por horizonte</h4>
  <div class="table-wrap"><table class="t"><thead><tr><th>Horizonte</th><th class="num">Peor 10 % (P10)</th><th class="num">Mediana</th><th class="num">Mejor 10 % (P90)</th><th class="num">Prob. de pérdida</th><th class="num">Pérdida media en el peor 10 %</th><th class="num" title="Mediana ÷ pérdida media del peor 10 %: rentabilidad por unidad de riesgo">Rent./riesgo</th><th class="num" title="Puntuación 0-10 del horizonte; pasa el ratón para ver los criterios">Puntuación</th><th class="num">Muestras</th></tr></thead><tbody>
    ${["corto", "medio", "largo"].map((k) => { const h = H[k]; return h && h.samples ? `<tr><td>${esc(h.label)}</td><td class="num neg">${pct(h.p10, 1, true)}</td><td class="num ${cls(h.p50)}">${pct(h.p50, 1, true)}</td>
      <td class="num pos">${pct(h.p90, 1, true)}</td><td class="num">${pct(h.prob_loss, 0)}</td><td class="num neg">${pct(h.expected_shortfall_10, 1)}</td><td class="num ${cls(h.return_per_risk)}">${num(h.return_per_risk, 2)}</td>
      <td class="num">${SC[k] ? `<span class="badge ${SC[k].score >= 7 ? "green" : SC[k].score >= 4 ? "" : "amber"}" title="${esc(SC[k].criteria.map((c) => "✓ " + c).concat(SC[k].missing.map((c) => "✗ " + c)).join("\n"))}">${num(SC[k].score, 1)}</span>` : "n/d"}</td>
      <td class="num" title="Ventanas solapadas (muestras) y ventanas que no se solapan">${h.samples}${h.independent_windows != null ? ` <span class="muted">(${h.independent_windows} indep.)</span>` : ""}</td></tr>`
      : `<tr><td>${esc((h && h.label) || k)}</td><td colspan="8" class="muted">Histórico insuficiente</td></tr>`; }).join("")}</tbody></table></div>
  <div class="xs muted" style="margin-top:6px">${esc(tc.note)} Distribución de rentabilidades pasadas en ventanas solapadas (${tc.sessions} cierres desde ${dt(tc.since)}); no es una previsión.</div>`;
  const S = tc.series;
  chart(box.querySelector("#tech-chart"), { grid: { left: 8, right: 12, top: 26, bottom: 8, containLabel: true }, legend: { top: 0, textStyle: { color: cssVar("--text-2"), fontSize: 11 } },
    tooltip: { trigger: "axis", valueFormatter: (v) => money(v, ccy) }, xAxis: { type: "category", data: S.dates, ...axis({ splitLine: { show: false } }) }, yAxis: { type: "value", scale: true, ...axis() },
    series: [{ name: "Precio", type: "line", showSymbol: false, data: S.close, lineStyle: { width: 1.6, color: cssVar("--accent") }, itemStyle: { color: cssVar("--accent") } },
      { name: "Media 50", type: "line", showSymbol: false, data: S.sma50, lineStyle: { width: 1.1, color: cssVar("--text-2") }, itemStyle: { color: cssVar("--text-2") } },
      { name: "Media 200", type: "line", showSymbol: false, data: S.sma200, lineStyle: { width: 1.1, type: "dashed", color: cssVar("--muted") }, itemStyle: { color: cssVar("--muted") } }] });
  chart(box.querySelector("#rsi-chart"), { grid: { left: 8, right: 26, top: 8, bottom: 8, containLabel: true }, tooltip: { trigger: "axis", valueFormatter: (v) => num(v, 0) },
    xAxis: { type: "category", data: S.dates, show: false }, yAxis: { type: "value", min: 0, max: 100, interval: 30, ...axis() },
    series: [{ name: "RSI 14", type: "line", showSymbol: false, data: S.rsi14, lineStyle: { width: 1.2, color: cssVar("--text-2") }, itemStyle: { color: cssVar("--text-2") },
      markLine: { silent: true, symbol: "none", lineStyle: { color: cssVar("--muted"), type: "dashed" }, label: { color: cssVar("--muted"), fontSize: 10 }, data: [{ yAxis: 70 }, { yAxis: 30 }] } }] });
}

function planRender(box, pl) {
  const pol = pl.coresat ? pl.coresat.policy : null;
  const mix = pl.coresat ? `<div class="xs muted" style="margin-top:10px">Tu cartera hoy: núcleo ${pct(pl.coresat.core_pct, 0)} · satélite ${pct(pl.coresat.satellite_pct, 0)} (límite ${pct(pol.max_satellite_pct, 0)}, ${esc(pol.source)}) · efectivo ${pct(pl.coresat.cash_pct, 0)}.
    <a class="link" href="#/estrategia">Ver núcleo y satélite</a></div>` : "";
  if (!pl.available) { box.innerHTML = emptyState("Sin propuesta", pl.reason || "") + mix; return; }
  const keys = Object.keys(pl.plans);
  let cur = keys.includes("medio") ? "medio" : keys[0];
  const badge = { mantener: "green", revisar: "amber", "valorar venta": "red" };
  const draw = () => {
    const p = pl.plans[cur], ex = pl.exit ? pl.exit[cur] : null, core = p.kind === "nucleo";
    const k = (label, value, hint, c = "") => `<div class="kpi"><div class="label">${label}</div><div class="value ${c}" style="font-size:20px">${value}</div><div class="hint">${hint}</div></div>`;
    box.innerHTML = `<div class="row" style="margin-bottom:10px;gap:8px"><span class="badge ${core ? "green" : ""}">${core ? "Núcleo · largo plazo" : "Satélite · idea concreta"}</span>
        <span class="small muted">Perfil de riesgo: ${esc(pl.tolerance)}${pl.profile_set ? "" : ' (sin perfil guardado: se usa «media»; <a class="link" href="#/estrategia">complétalo</a>)'} · patrimonio ${eur(pl.total_eur, 0)} · efectivo ${eur(pl.cash_eur, 0)}</span>
        ${keys.length > 1 ? `<div class="tabs sm" id="plan-hz" style="margin-left:auto">${keys.map((h) => `<button data-h="${h}" class="${h === cur ? "on" : ""}">${esc(pl.plans[h].label)}</button>`).join("")}</div>` : ""}</div>
      <div class="grid g4">
        ${k("Cuánto comprar", p.shares ? `${qty(p.shares)} ${core ? "part." : "acc."}` : "0", p.shares ? `${eur(p.amount_eur, 0)} · quedaría en el ${pct(p.weight_after, 1)} del patrimonio` : "no cabe con los límites actuales")}
        ${core ? k("Stop", "Sin stop", "el núcleo no se vende por caídas del mercado") : k("Stop", money(p.stop, p.currency), `−${pct(p.stop_pct, 1)} desde ${money(p.entry, p.currency)}`, "neg")}
        ${core ? k("Aportación mensual", p.monthly_eur ? eur(p.monthly_eur, 0) : "n/d", p.in_model ? `según la cartera ${esc(p.model.toLowerCase())}` : "no es un vehículo de tu cartera modelo")
               : k("Objetivo", money(p.target, p.currency), `+${pct(p.target_pct, 1)} · ${num(p.reward_risk, 1)} veces lo arriesgado`, "pos")}
        ${core ? k("Comisión estimada", eur(p.est_fees_eur), "según el modelo de comisiones de Ajustes")
               : k("Si salta el stop / si llega al objetivo", p.shares ? `<span class="neg">−${eur(p.loss_if_stop_eur, 0)}</span> / <span class="pos">+${eur(p.gain_if_target_eur, 0)}</span>` : "—", `riesgo máximo por idea: ${pct(p.risk_pct, 1)} del patrimonio (${eur(p.risk_budget_eur, 0)})`)}
      </div>
      <div class="grid g2" style="margin-top:14px">
        <div><h4>Por qué ese importe</h4><div class="table-wrap"><table class="t"><thead><tr><th>Límite</th><th class="num">Permite hasta</th></tr></thead><tbody>
          ${p.caps.map((c) => `<tr ${c.binding ? 'style="background:var(--accent-soft)"' : ""}><td style="white-space:normal"><b>${esc(c.name)}</b>${c.binding ? ' <span class="badge green">manda</span>' : ""}<div class="xs muted">${esc(c.why)}</div></td><td class="num">${eur(c.amount_eur, 0)}</td></tr>`).join("")}
          </tbody></table></div><div class="xs muted" style="margin-top:6px">Se aplica el más restrictivo y se redondea hacia abajo a un número entero.</div></div>
        <div><h4>${core ? "Cuándo se vende" : "Reglas de salida"}</h4><ul class="small" style="margin:6px 0 0;padding-left:18px">${p.exit_rules.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
          ${p.notes.length ? `<div class="notice warn small" style="margin-top:10px">${p.notes.map(esc).join("<br>")}</div>` : ""}</div>
      </div>
      ${ex ? `<div class="sep"></div><div class="row" style="gap:8px"><h4 style="margin:0">Revisión de tu posición</h4><span class="badge ${badge[ex.verdict] || ""}">${esc(ex.verdict)}</span>
          <span class="small muted">${ex.days_held} días en cartera · ${pct(ex.pnl_pct, 1, true)} desde tu precio medio${ex.trailing_stop != null ? ` · stop dinámico ${money(ex.trailing_stop, p.currency)}` : ""}</span></div>
        <ul class="small" style="margin:8px 0 0;padding-left:18px">${ex.reasons.map((r) => `<li>${esc(r.text)}</li>`).join("")}</ul>${ex.tax_note ? `<div class="xs muted" style="margin-top:6px">${esc(ex.tax_note)}</div>` : ""}` : ""}
      <div class="row" style="margin-top:14px;gap:10px">${p.shares ? `<a class="btn" href="#/operaciones?ticker=${encodeURIComponent(pl.ticker)}&cantidad=${p.shares}&motivo=${encodeURIComponent(`Propuesta de tamaño (${p.label}): límite «${p.binding}»` + (core ? "" : `; stop ${num(p.stop, 2)} y objetivo ${num(p.target, 2)} ${p.currency}`))}">Preparar orden con esta cantidad</a>` : ""}
        <span class="xs muted" style="flex:1;min-width:240px">${esc(pl.disclaimer)}</span></div>${mix}
      <div class="xs muted" style="margin-top:4px">${esc(pl.method)}</div>`;
    box.querySelectorAll("#plan-hz button").forEach((b) => b.onclick = () => { cur = b.dataset.h; draw(); });
  };
  draw();
}
