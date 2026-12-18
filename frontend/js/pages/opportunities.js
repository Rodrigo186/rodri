import { api, esc, pct, num, big, money, logo, emptyState, busy, toast, modal, sortTable, dt } from "../core.js";

export default async function (view, _arg, alive) {
  const d = await api("/opportunities");
  if (!alive()) return;
  const items = d.items.map((x) => ({ ...x, score_n: x.score ? x.score.score : null, cagr5: x.ratios ? x.ratios.revenue_cagr_5y : null,
    opm: x.ratios ? x.ratios.operating_margin : null, roe: x.ratios ? x.ratios.roe : null, pe: x.valuation ? x.valuation.pe : null,
    fcfy: x.valuation ? x.valuation.fcf_yield : null, central: x.valuation && x.valuation.scenarios && x.valuation.scenarios.available ? x.valuation.scenarios.scenarios.central.implied_annual_return : null }));
  const sectors = [...new Set(items.map((x) => x.sector || "—"))].sort();
  view.innerHTML = `<div class="page-head"><div><h1>Centro de oportunidades</h1><div class="sub">${items.length} empresas y fondos en investigación, de ${sectors.length} sectores y varios mercados. Cifras de SEC EDGAR y cotizaciones; cualitativo pendiente de verificación.</div></div>
    <div class="actions"><button class="btn" id="add">Añadir empresa</button><button class="btn primary" id="sync">Actualizar fundamentales</button></div></div>
    <div class="card"><div class="row" style="margin-bottom:12px"><input id="q" placeholder="Buscar…" style="max-width:260px">
      <select id="sec" style="max-width:220px"><option value="">Todos los sectores</option>${sectors.map((s) => `<option>${esc(s)}</option>`).join("")}</select>
      <button class="btn sm" id="cmp" disabled>Comparar seleccionadas</button></div>
    <div class="table-wrap"><table class="t" id="tbl"><thead><tr><th></th><th data-k="name">Empresa</th><th data-k="sector">Sector · país</th><th data-k="price" class="num">Precio</th>
      <th data-k="cagr5" class="num">Crec. ingresos 5a</th><th data-k="opm" class="num">Margen op.</th><th data-k="roe" class="num">ROE</th><th data-k="pe" class="num">PER</th><th data-k="fcfy" class="num">Rent. FCF</th>
      <th data-k="central" class="num" title="Rentabilidad anual implícita escenario central (modelo)">Escenario central*</th><th data-k="score_n" class="num">Calidad</th><th></th></tr></thead><tbody></tbody></table></div>
    <div class="xs muted" style="margin-top:8px">* Rentabilidad anual implícita a 10 años con hipótesis del modelo (ver ficha). Calidad: puntuación 0-10 por ROE, márgenes, crecimiento y deuda. No son recomendaciones.</div></div>`;
  const sel = new Set();
  const render = (x) => `<tr class="click" data-t="${esc(x.ticker)}"><td><input type="checkbox" data-c="${esc(x.ticker)}" ${sel.has(x.ticker) ? "checked" : ""} style="width:auto"></td>
    <td><div class="asset-cell">${logo(x.ticker, x.name)}<div><div class="nm">${esc(x.name || x.ticker)}</div><div class="xs muted ticker">${esc(x.ticker)}${x.type !== "stock" ? " · " + esc(x.type.toUpperCase()) : ""}</div></div></div></td>
    <td class="small">${esc(x.sector || "—")}<div class="xs muted">${esc(x.country || "")}</div></td><td class="num">${x.price ? money(x.price, x.qccy) : '<span class="muted">n/d</span>'}</td>
    <td class="num">${pct(x.cagr5, 1)}</td><td class="num">${pct(x.opm, 1)}</td><td class="num">${pct(x.roe, 1)}</td><td class="num">${num(x.pe, 1)}</td><td class="num">${pct(x.fcfy, 1)}</td>
    <td class="num">${pct(x.central, 1, true)}</td><td class="num">${x.score ? `<span class="badge ${x.score.score >= 7 ? "green" : x.score.score >= 4 ? "" : "amber"}">${x.score.score}/10</span>` : "n/d"}</td>
    <td><button class="btn ghost sm" data-info="${esc(x.ticker)}">Ficha</button></td></tr>`;
  const tbl = view.querySelector("#tbl");
  const st = sortTable(tbl, items, render, "score_n");
  const bind = () => {
    tbl.querySelectorAll("tr[data-t]").forEach((tr) => tr.onclick = (e) => { if (e.target.closest("input,button")) return; location.hash = "#/activo/" + encodeURIComponent(tr.dataset.t); });
    tbl.querySelectorAll("[data-c]").forEach((c) => c.onchange = () => { c.checked ? sel.add(c.dataset.c) : sel.delete(c.dataset.c); view.querySelector("#cmp").disabled = sel.size < 2; });
    tbl.querySelectorAll("[data-info]").forEach((b) => b.onclick = () => card(items.find((x) => x.ticker === b.dataset.info)));
  };
  bind();
  const filter = () => { const q = view.querySelector("#q").value.toLowerCase(), s = view.querySelector("#sec").value;
    st.setRows(items.filter((x) => (!q || (x.name || "").toLowerCase().includes(q) || x.ticker.toLowerCase().includes(q)) && (!s || (x.sector || "—") === s))); bind(); };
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
    <div class="sep"></div><h4>Fuentes utilizadas</h4><ul class="small">${(x.sources || []).map((s) => `<li>${s.startsWith("http") ? `<a class="link" href="${esc(s)}" target="_blank" rel="noopener noreferrer">${esc(s)}</a>` : esc(s)}</li>`).join("") || "<li>—</li>"}</ul>
    ${p ? `<div class="xs muted">${esc(p.seed_note)} (${esc(p.seed_date)})</div>` : ""}${x.last_filed ? `<div class="xs muted">Último documento SEC: ${dt(x.last_filed)}</div>` : ""}`,
    foot: `<a class="btn" href="#/activo/${encodeURIComponent(x.ticker)}" data-close>Abrir página completa</a>` });
}

function compare(list) {
  const rows = [["Sector", (x) => esc(x.sector || "—")], ["País", (x) => esc(x.country || "—")], ["Crec. ingresos 5a", (x) => pct(x.cagr5, 1)], ["Margen operativo", (x) => pct(x.opm, 1)],
    ["ROE", (x) => pct(x.roe, 1)], ["PER", (x) => num(x.pe, 1)], ["Rent. FCF", (x) => pct(x.fcfy, 1)], ["Escenario central", (x) => pct(x.central, 1, true)], ["Calidad", (x) => x.score ? x.score.score + "/10" : "n/d"],
    ["Ventaja competitiva", (x) => `<span class="xs">${esc(x.profile ? x.profile.moat : "n/d")}</span>`]];
  modal({ title: "Comparación", wide: true, body: `<div class="table-wrap"><table class="t"><thead><tr><th></th>${list.map((x) => `<th>${esc(x.ticker)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(([l, f]) => `<tr><td class="muted">${l}</td>${list.map((x) => `<td style="white-space:normal">${f(x)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` });
}
