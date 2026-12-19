import { api, esc, pct, num, big, money, logo, emptyState, busy, toast, modal, sortTable, dt } from "../core.js";

export default async function (view, _arg, alive) {
  const d = await api("/opportunities");
  if (!alive()) return;
  const items = d.items.map((x) => ({ ...x, score_n: x.score ? x.score.score : null, cagr5: x.ratios ? x.ratios.revenue_cagr_5y : null,
    opm: x.ratios ? x.ratios.operating_margin : null, roe: x.ratios ? x.ratios.roe : null, pe: x.valuation ? x.valuation.pe : null,
    fcfy: x.valuation ? x.valuation.fcf_yield : null,
    r3m: x.technical ? x.technical.ret_3m : null, r12m: x.technical ? x.technical.ret_12m : null, rsi: x.technical ? x.technical.rsi14 : null, vol: x.technical ? x.technical.vol_1y : null,
    hz_corto: x.horizons && x.horizons.corto ? x.horizons.corto.score : null, hz_medio: x.horizons && x.horizons.medio ? x.horizons.medio.score : null,
    hz_largo: x.horizons && x.horizons.largo ? x.horizons.largo.score : null,
    sharpe: x.risk ? x.risk.sharpe : null, sortino: x.risk ? x.risk.sortino : null, mdd: x.risk ? x.risk.max_drawdown : null,
    beta: x.risk ? x.risk.beta : null, corrp: x.risk ? x.risk.corr_portfolio : null, central: x.valuation && x.valuation.scenarios && x.valuation.scenarios.available ? x.valuation.scenarios.scenarios.central.implied_annual_return : null }));
  const HZ = { corto: "Corto (1-3 meses)", medio: "Medio (3-12 meses)", largo: "Largo (> 1 año)" };
  let hz = "medio";
  const sectors = [...new Set(items.map((x) => x.sector || "—"))].sort();
  view.innerHTML = `<div class="page-head"><div><h1>Centro de oportunidades</h1><div class="sub">${items.length} empresas y fondos en investigación, de ${sectors.length} sectores y varios mercados, ordenados por <b>rentabilidad por unidad de riesgo</b> en el horizonte elegido. Datos técnicos (cotizaciones) y fundamentales (SEC EDGAR); cualitativo pendiente de verificación.</div></div>
    <div class="actions"><button class="btn" id="add">Añadir empresa</button><button class="btn primary" id="sync">Actualizar fundamentales</button></div></div>
    <div class="card"><div class="row" style="margin-bottom:12px"><input id="q" placeholder="Buscar…" style="max-width:260px">
      <select id="sec" style="max-width:220px"><option value="">Todos los sectores</option>${sectors.map((s) => `<option>${esc(s)}</option>`).join("")}</select>
      <div class="tabs" id="hz">${Object.entries(HZ).map(([k, l]) => `<button data-h="${k}" class="${k === hz ? "on" : ""}">${l}</button>`).join("")}</div>
      <div class="tabs" id="vw"><button data-v="riesgo" class="on">Riesgo y rentabilidad</button><button data-v="fund">Fundamentales</button></div>
      <button class="btn sm" id="cmp" disabled>Comparar seleccionadas</button></div>
    <div class="table-wrap"><table class="t" id="tbl"><thead></thead><tbody></tbody></table></div>
    <div class="xs muted" style="margin-top:8px"><b>Puntuación</b> (0-10): criterios técnicos, fundamentales y de riesgo del horizonte elegido; los que no aplican a un activo (p. ej. PER en un ETF) no cuentan. A igual puntuación manda <b>Rent./riesgo</b>: mediana histórica dividida entre la pérdida media del peor 10 % de los casos.
      <b>P10 · mediana · P90</b>: peor 10 %, caso central y mejor 10 % de las rentabilidades pasadas a ese plazo. <b>Sharpe, Sortino, caída máxima, beta y correlación</b>: últimos ${num(d.risk_years, 0)} años en euros con dividendos${d.benchmark ? `, índice de referencia ${esc(d.benchmark)}` : " (sin índice de referencia sincronizado: beta no disponible)"}, tipo sin riesgo ${pct(d.risk_free.rate, 1)} (${esc(d.risk_free.source)}).
      * Rentabilidad anual implícita a 10 años con hipótesis del modelo. ${esc(d.risk_note)} Son filtros para priorizar la investigación, no recomendaciones ni previsiones.</div></div>`;
  const sel = new Set();
  let vw = "riesgo";
  const cl = (v) => v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : "";
  const HEAD = { riesgo: `<th data-k="rpr" class="num" title="Mediana histórica ÷ pérdida media del peor 10 % de los casos, para el horizonte elegido">Rent./riesgo</th>
      <th data-k="p10" class="num" title="Peor 10 % histórico para el horizonte">P10</th><th data-k="p50" class="num" title="Caso central histórico">Mediana</th><th data-k="p90" class="num" title="Mejor 10 % histórico">P90</th>
      <th data-k="ploss" class="num" title="Porcentaje de periodos pasados que terminaron en pérdidas">Prob. pérdida</th>
      <th data-k="sharpe" class="num" title="Rentabilidad sobre el tipo sin riesgo por unidad de volatilidad">Sharpe</th><th data-k="sortino" class="num" title="Como Sharpe, pero solo penaliza las caídas">Sortino</th>
      <th data-k="mdd" class="num" title="Peor caída desde un máximo">Caída máx.</th><th data-k="beta" class="num" title="Sensibilidad frente al índice de referencia">Beta</th>
      <th data-k="corrp" class="num" title="Correlación con tu cartera actual: cuanto más baja, más diversifica">Corr. cartera</th><th data-k="vol" class="num">Volat. 1a</th>`,
    fund: `<th data-k="r3m" class="num">Rent. 3M</th><th data-k="r12m" class="num">Rent. 12M</th><th data-k="rsi" class="num">RSI</th>
      <th data-k="cagr5" class="num">Crec. ingresos 5a</th><th data-k="opm" class="num">Margen op.</th><th data-k="roe" class="num">ROE</th><th data-k="pe" class="num">PER</th><th data-k="fcfy" class="num">Rent. FCF</th>
      <th data-k="central" class="num" title="Rentabilidad anual implícita escenario central (modelo)">Escenario central*</th><th data-k="score_n" class="num">Calidad</th>` };
  const head = () => `<tr><th></th><th data-k="name">Empresa</th><th data-k="sector">Sector · país</th><th data-k="price" class="num">Precio</th>
      <th data-k="rank" class="num" title="Puntuación 0-10 del horizonte elegido; a igual puntuación, mayor rentabilidad por unidad de riesgo">Puntuación</th>${HEAD[vw]}<th></th></tr>`;
  const render = (x) => `<tr class="click" data-t="${esc(x.ticker)}"><td><input type="checkbox" data-c="${esc(x.ticker)}" ${sel.has(x.ticker) ? "checked" : ""} style="width:auto"></td>
    <td><div class="asset-cell">${logo(x.ticker, x.name)}<div><div class="nm">${esc(x.name || x.ticker)}</div><div class="xs muted ticker">${esc(x.ticker)}${x.type !== "stock" ? " · " + esc(x.type.toUpperCase()) : ""}</div></div></div></td>
    <td class="small">${esc(x.sector || "—")}<div class="xs muted">${esc(x.country || "")}</div></td><td class="num">${x.price ? money(x.price, x.qccy) : '<span class="muted">n/d</span>'}</td>
    <td class="num">${x.hz_sel != null ? `<span class="badge ${x.hz_sel >= 7 ? "green" : x.hz_sel >= 4 ? "" : "amber"}">${num(x.hz_sel, 1)}</span>` : "n/d"}</td>
    ${vw === "riesgo" ? `<td class="num ${cl(x.rpr)}">${num(x.rpr, 2)}</td>
    <td class="num neg">${pct(x.p10, 0, true)}</td><td class="num ${cl(x.p50)}">${pct(x.p50, 1, true)}</td><td class="num pos">${pct(x.p90, 0, true)}</td>
    <td class="num">${pct(x.ploss, 0)}</td><td class="num ${cl(x.sharpe)}">${num(x.sharpe, 2)}</td><td class="num ${cl(x.sortino)}">${num(x.sortino, 2)}</td>
    <td class="num neg">${pct(x.mdd, 0)}</td><td class="num">${num(x.beta, 2)}</td><td class="num">${num(x.corrp, 2)}</td><td class="num">${pct(x.vol, 0)}</td>`
    : `<td class="num ${cl(x.r3m)}">${pct(x.r3m, 1, true)}</td><td class="num ${cl(x.r12m)}">${pct(x.r12m, 1, true)}</td><td class="num">${num(x.rsi, 0)}</td>
    <td class="num">${pct(x.cagr5, 1)}</td><td class="num">${pct(x.opm, 1)}</td><td class="num">${pct(x.roe, 1)}</td><td class="num">${num(x.pe, 1)}</td><td class="num">${pct(x.fcfy, 1)}</td>
    <td class="num">${pct(x.central, 1, true)}</td><td class="num">${x.score ? `<span class="badge ${x.score.score >= 7 ? "green" : x.score.score >= 4 ? "" : "amber"}">${x.score.score}/10</span>` : "n/d"}</td>`}
    <td><button class="btn ghost sm" data-info="${esc(x.ticker)}">Ficha</button></td></tr>`;
  const tbl = view.querySelector("#tbl");
  const setHz = () => items.forEach((x) => { const rr = (x.risk_reward && x.risk_reward[hz]) || {};
    x.hz_sel = x["hz_" + hz]; x.rpr = rr.return_per_risk ?? null; x.p10 = rr.p10 ?? null; x.p50 = rr.p50 ?? null; x.p90 = rr.p90 ?? null; x.ploss = rr.prob_loss ?? null;
    // orden: puntuación y, a igualdad, rentabilidad por unidad de riesgo (acotada para no alterar el orden por puntuación)
    x.rank = x.hz_sel == null ? null : x.hz_sel * 100 + Math.max(-4.9, Math.min(4.9, x.rpr ?? -4.9)); });
  setHz();
  tbl.querySelector("thead").innerHTML = head();
  let st = sortTable(tbl, items, render, "rank");
  // un solo manejador para toda la tabla: sigue funcionando después de reordenar o filtrar
  const bind = () => {};
  tbl.addEventListener("click", (e) => {
    const info = e.target.closest("[data-info]");
    if (info) { card(items.find((x) => x.ticker === info.dataset.info)); return; }
    if (e.target.closest("input,button,th")) return;
    const tr = e.target.closest("tr[data-t]");
    if (tr) location.hash = "#/activo/" + encodeURIComponent(tr.dataset.t);
  });
  tbl.addEventListener("change", (e) => { const c = e.target.closest("[data-c]"); if (!c) return;
    c.checked ? sel.add(c.dataset.c) : sel.delete(c.dataset.c); view.querySelector("#cmp").disabled = sel.size < 2; });
  const filter = () => { const q = view.querySelector("#q").value.toLowerCase(), s = view.querySelector("#sec").value;
    st.setRows(items.filter((x) => (!q || (x.name || "").toLowerCase().includes(q) || x.ticker.toLowerCase().includes(q)) && (!s || (x.sector || "—") === s))); bind(); };
  view.querySelectorAll("#hz button").forEach((b) => b.onclick = () => { hz = b.dataset.h; view.querySelectorAll("#hz button").forEach((x) => x.classList.toggle("on", x === b));
    setHz(); filter(); });
  view.querySelectorAll("#vw button").forEach((b) => b.onclick = () => { vw = b.dataset.v; view.querySelectorAll("#vw button").forEach((x) => x.classList.toggle("on", x === b));
    tbl.querySelector("thead").innerHTML = head(); st = sortTable(tbl, items, render, "rank"); filter(); });
  view.querySelector("#q").oninput = filter; view.querySelector("#sec").onchange = filter;
  view.querySelector("#sync").onclick = (e) => busy(e.currentTarget, async () => {
    const r = await api("/agents/financiero/run", { method: "POST" });
    const ok = Object.values(r).filter((x) => x.ok).length; toast(`Fundamentales actualizados: ${ok} empresas (SEC EDGAR). ${Object.keys(r).length - ok} sin datos/errores.`);
    await api("/agents/investigacion/run", { method: "POST" }); window.dispatchEvent(new HashChangeEvent("hashchange")); });
  view.querySelector("#cmp").onclick = () => compare(items.filter((x) => sel.has(x.ticker)));
  view.querySelector("#add").onclick = () => modal({ title: "Añadir empresa o fondo a investigación",
    body: `<div class="form-grid"><label class="f">Ticker<input id="a-t" placeholder="p. ej. MSFT, SAN.MC, VWCE"><span class="help">Como en Yahoo Finance si cotiza fuera de EE. UU.</span></label>
      <label class="f">Símbolo Yahoo (opcional)<input id="a-y" placeholder="p. ej. VWCE.DE"></label><label class="f">Nombre<input id="a-n"></label>
      <label class="f">Tipo<select id="a-ty"><option value="stock">Acción</option><option value="etf">ETF</option><option value="fund">Fondo</option></select></label>
      <label class="f">Sector<input id="a-s"></label><label class="f">País<input id="a-c"></label><label class="f">Divisa<input id="a-cc" placeholder="USD, EUR…"></label></div>`,
    foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="a-ok">Añadir</button>`,
    onMount: (m, close) => m.querySelector("#a-ok").onclick = async () => {
      const g = (id) => m.querySelector(id).value.trim() || null;
      try { await api("/watchlist", { method: "POST", body: { ticker: g("#a-t"), yahoo_symbol: g("#a-y"), name: g("#a-n"), type: g("#a-ty"), sector: g("#a-s"), country: g("#a-c"), currency: g("#a-cc") } });
        close(); toast("Añadida. Pulsa «Actualizar datos» en su ficha para descargar cifras."); window.dispatchEvent(new HashChangeEvent("hashchange")); } catch (e) { toast(e.message, true); } } });
}

function card(x) {
  const p = x.profile, v = x.valuation, s = v && v.scenarios && v.scenarios.available ? v.scenarios : null;
  modal({ title: `${x.name || x.ticker} (${x.ticker})`, wide: true, body: `
    <div class="grid g2"><div><h4>Descripción del negocio</h4><p class="small">${esc(p ? p.description : x.description || "n/d")}</p>
      <h4>Ventajas competitivas</h4><p class="small">${esc(p ? p.moat : "n/d")}</p><h4>Calidad del modelo de negocio</h4><p class="small">${esc(p ? p.quality : "n/d")}</p>
      <h4>Riesgos</h4><ul class="small">${p ? p.risks.map((r) => `<li>${esc(r)}</li>`).join("") : "<li>n/d</li>"}</ul></div>
    <div><h4>Crecimiento y rentabilidad</h4><dl class="kv"><dt>Crec. ingresos 3a / 5a / 10a</dt><dd>${x.ratios ? `${pct(x.ratios.revenue_cagr_3y, 1)} / ${pct(x.ratios.revenue_cagr_5y, 1)} / ${pct(x.ratios.revenue_cagr_10y, 1)}` : "n/d"}</dd>
      <dt>Margen operativo / neto</dt><dd>${x.ratios ? `${pct(x.ratios.operating_margin, 1)} / ${pct(x.ratios.net_margin, 1)}` : "n/d"}</dd><dt>ROE</dt><dd>${x.ratios ? pct(x.ratios.roe, 1) : "n/d"}</dd>
      <dt>Caja neta</dt><dd>${x.ratios ? big(x.ratios.net_cash, x.fund_unit) : "n/d"}</dd></dl>
      <h4 style="margin-top:12px">Valoración</h4><dl class="kv"><dt>Capitalización</dt><dd>${v ? big(v.market_cap_eur, "€") : "n/d"}</dd><dt>PER</dt><dd>${v ? num(v.pe, 1) : "n/d"}</dd><dt>Rent. FCF</dt><dd>${v ? pct(v.fcf_yield, 1) : "n/d"}</dd></dl>
      <h4 style="margin-top:12px">Escenarios (rentabilidad anual implícita a 10 años)</h4>
      ${s ? `<dl class="kv">${["favorable", "central", "desfavorable"].map((k) => `<dt>${k}</dt><dd>${pct(s.scenarios[k].implied_annual_return, 1, true)} <span class="muted xs">(g ${pct(s.scenarios[k].growth, 0)}, ${s.scenarios[k].multiple}×)</span></dd>`).join("")}</dl>
        <div class="xs muted">${esc(s.method)}</div>` : '<div class="small muted">Sin datos suficientes (sincroniza fundamentales y cotización).</div>'}</div></div>
    <div class="sep"></div><h4>Cribado por horizonte</h4>
    ${x.horizons && Object.keys(x.horizons).length ? `<div class="grid g3">${["corto", "medio", "largo"].filter((k) => x.horizons[k]).map((k) => `<div><b>${k[0].toUpperCase() + k.slice(1)} plazo: ${num(x.horizons[k].score, 1)}/10</b>
      <ul class="xs">${x.horizons[k].criteria.map((c) => `<li class="pos">✓ ${esc(c)}</li>`).join("")}${x.horizons[k].missing.map((c) => `<li class="muted">✗ ${esc(c)}</li>`).join("")}${(x.horizons[k].na || []).map((c) => `<li class="muted" title="No aplica a este activo o falta el dato: no cuenta en la nota">– ${esc(c)} <i>(no aplica)</i></li>`).join("")}</ul>
      ${x.risk_reward && x.risk_reward[k] && x.risk_reward[k].p10 != null ? `<div class="xs muted">Histórico ${esc(x.risk_reward[k].label)}: P10 ${pct(x.risk_reward[k].p10, 1, true)} · mediana ${pct(x.risk_reward[k].p50, 1, true)} · P90 ${pct(x.risk_reward[k].p90, 1, true)} · pérdidas ${pct(x.risk_reward[k].prob_loss, 0)} de las veces · rent./riesgo ${num(x.risk_reward[k].return_per_risk, 2)}</div>` : ""}</div>`).join("")}</div>
      ${x.risk ? `<div class="row small" style="margin-top:10px;gap:6px"><span class="muted">Riesgo (${num(x.risk.years, 1)} años, EUR):</span><span class="badge">Sharpe ${num(x.risk.sharpe, 2)}</span><span class="badge">Sortino ${num(x.risk.sortino, 2)}</span>
        <span class="badge">Calmar ${num(x.risk.calmar, 2)}</span><span class="badge">Caída máx. ${pct(x.risk.max_drawdown, 0)}</span><span class="badge">Beta ${num(x.risk.beta, 2)}</span><span class="badge">Corr. cartera ${num(x.risk.corr_portfolio, 2)}</span></div>` : ""}`
      : '<div class="small muted">Sin históricos de precios ni fundamentales suficientes.</div>'}
    <div class="sep"></div><h4>Fuentes utilizadas</h4><ul class="small">${(x.sources || []).map((s) => `<li>${s.startsWith("http") ? `<a class="link" href="${esc(s)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>` : esc(s)}</li>`).join("") || "<li>—</li>"}</ul>
    ${p ? `<div class="xs muted">${esc(p.seed_note)} (${esc(p.seed_date)})</div>` : ""}${x.last_filed ? `<div class="xs muted">Último documento SEC: ${dt(x.last_filed)}</div>` : ""}`,
    foot: `<a class="btn" href="#/activo/${encodeURIComponent(x.ticker)}" data-close>Abrir página completa</a>` });
}

function compare(list) {
  const rows = [["Sector", (x) => esc(x.sector || "—")], ["País", (x) => esc(x.country || "—")], ["Crec. ingresos 5a", (x) => pct(x.cagr5, 1)], ["Margen operativo", (x) => pct(x.opm, 1)],
    ["ROE", (x) => pct(x.roe, 1)], ["PER", (x) => num(x.pe, 1)], ["Rent. FCF", (x) => pct(x.fcfy, 1)], ["Escenario central", (x) => pct(x.central, 1, true)],
    ["Rent. 3M / 12M", (x) => `${pct(x.r3m, 1, true)} / ${pct(x.r12m, 1, true)}`], ["RSI · volatilidad 1a", (x) => `${num(x.rsi, 0)} · ${pct(x.vol, 0)}`],
    ["Puntuación corto / medio / largo", (x) => `${num(x.hz_corto, 1)} / ${num(x.hz_medio, 1)} / ${num(x.hz_largo, 1)}`],
    ["Histórico 6 meses (P10 / mediana / P90)", (x) => x.risk_reward && x.risk_reward.medio && x.risk_reward.medio.p10 != null ? `${pct(x.risk_reward.medio.p10, 0, true)} / ${pct(x.risk_reward.medio.p50, 1, true)} / ${pct(x.risk_reward.medio.p90, 0, true)}` : "n/d"],
    ["Prob. de pérdida a 6 meses", (x) => x.risk_reward && x.risk_reward.medio ? pct(x.risk_reward.medio.prob_loss, 0) : "n/d"],
    ["Sharpe · Sortino · Calmar", (x) => `${num(x.sharpe, 2)} · ${num(x.sortino, 2)} · ${num(x.risk ? x.risk.calmar : null, 2)}`],
    ["Caída máxima · beta · corr. cartera", (x) => `${pct(x.mdd, 0)} · ${num(x.beta, 2)} · ${num(x.corrp, 2)}`], ["Calidad", (x) => x.score ? x.score.score + "/10" : "n/d"],
    ["Ventaja competitiva", (x) => `<span class="xs">${esc(x.profile ? x.profile.moat : "n/d")}</span>`]];
  modal({ title: "Comparación", wide: true, body: `<div class="table-wrap"><table class="t"><thead><tr><th></th>${list.map((x) => `<th>${esc(x.ticker)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(([l, f]) => `<tr><td class="muted">${l}</td>${list.map((x) => `<td style="white-space:normal">${f(x)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` });
}
