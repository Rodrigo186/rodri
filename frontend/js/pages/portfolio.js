import { api, esc, eur, pct, cls, num, qty, money, logo, sortTable, donut, emptyState, TYPE, dt } from "../core.js";

export default async function (view, _arg, alive) {
  const d = await api("/portfolio");
  if (!alive()) return;
  const s = d.summary, P = d.positions;
  const sectors = [...new Set(P.map((p) => p.sector))].sort(), types = [...new Set(P.map((p) => p.type))];
  view.innerHTML = `
  <div class="page-head"><div><h1>Cartera</h1><div class="sub">${P.length} posiciones · valor de mercado ${eur(s.market_value_eur)} · coste ${eur(s.cost_eur)} · efectivo ${eur(s.cash_eur)}</div></div>
    <div class="actions"><a class="btn" href="#/movimientos">Registrar / importar movimientos</a><a class="btn primary" href="#/operaciones">Preparar orden</a></div></div>
  ${(s.split_adjustments || []).length ? `<div class="notice small" style="margin-bottom:14px"><b>Splits aplicados:</b> ${s.split_adjustments.map((a) => `${esc(a.ticker)} ${a.ratio >= 1 ? num(a.ratio, 2) + " por 1" : "1 por " + num(1 / a.ratio, 2)} el ${esc(a.date)}`).join("; ")}. Las operaciones anteriores se muestran en acciones de hoy (cantidad × ratio, precio ÷ ratio; el importe no cambia). Tus registros originales no se modifican.</div>` : ""}
  <div class="card">
    <div class="row" style="margin-bottom:12px">
      <input id="q" placeholder="Buscar por nombre o ticker…" style="max-width:280px">
      <select id="f-sector" style="max-width:200px"><option value="">Todos los sectores</option>${sectors.map((x) => `<option>${esc(x)}</option>`).join("")}</select>
      <select id="f-type" style="max-width:160px"><option value="">Todos los tipos</option>${types.map((x) => `<option value="${esc(x)}">${esc(TYPE[x] || x)}</option>`).join("")}</select>
      <select id="f-pnl" style="max-width:170px"><option value="">Ganancias y pérdidas</option><option value="g">Solo en ganancias</option><option value="l">Solo en pérdidas</option></select>
    </div>
    <div class="table-wrap"><table class="t" id="tbl"><thead><tr>
      <th data-k="name">Activo</th><th data-k="quantity" class="num">Acciones</th><th data-k="avg_price" class="num">Precio medio</th><th data-k="price" class="num">Precio actual</th>
      <th data-k="cost_eur" class="num">Capital invertido</th><th data-k="market_value_eur" class="num">Valor actual</th><th data-k="pnl_eur" class="num">P/G €</th><th data-k="pnl_pct" class="num">P/G %</th>
      <th data-k="day_change_pct" class="num">Día</th><th data-k="weight" class="num">Peso</th></tr></thead><tbody></tbody>
      <tfoot><tr><td>Total</td><td></td><td></td><td></td><td class="num">${eur(s.cost_eur)}</td><td class="num">${eur(s.market_value_eur)}</td><td class="num ${cls(s.unrealized_pnl_eur)}">${eur(s.unrealized_pnl_eur)}</td>
      <td class="num ${cls(s.unrealized_pnl_eur)}">${pct(s.cost_eur ? s.unrealized_pnl_eur / s.cost_eur : null, 2, true)}</td><td></td><td class="num">100 %</td></tr></tfoot></table></div>
    <div class="xs muted" style="margin-top:10px">Precio medio en la divisa del activo (sin comisiones). Capital invertido = coste FIFO en EUR con comisiones y tipo de cambio de cada compra. Valor actual con el tipo de cambio del BCE más reciente.</div>
  </div>
  <div class="grid g3" style="margin-top:16px">${["ticker:Por empresa", "sector:Por sector", "country:Por país", "currency:Por divisa", "type:Por tipo de activo"].map((x) => {
    const [k, t] = x.split(":"); return `<div class="card"><div class="card-head"><h3>${t}</h3></div><div class="chart sm" id="g-${k}"></div></div>`; }).join("")}
    <div class="card"><div class="card-head"><h3>Ganancias realizadas</h3></div>${s.realized_pnl_eur || (d.realized && d.realized.length) ? "" : ""}
      <dl class="kv"><dt>P/G realizada</dt><dd class="${cls(s.realized_pnl_eur)}">${eur(s.realized_pnl_eur)}</dd><dt>Dividendos</dt><dd>${eur(s.dividends_eur)}</dd>
      <dt>Intereses</dt><dd>${eur(s.interest_eur)}</dd><dt>Comisiones</dt><dd>${eur(s.fees_eur)}</dd><dt>Impuestos registrados</dt><dd>${eur(s.taxes_eur)}</dd></dl>
      <a class="btn sm" href="#/riesgos" style="margin-top:12px">Ver fiscalidad estimada</a></div>
  </div>`;
  if (!P.length) { view.querySelector("#tbl tbody").innerHTML = `<tr><td colspan="10">${emptyState("Sin posiciones", "Importa o registra tus movimientos para ver tu cartera.")}</td></tr>`; return; }
  const render = (p) => `<tr class="click" data-t="${esc(p.ticker)}"><td><div class="asset-cell">${logo(p.ticker, p.name)}<div><div class="nm">${esc(p.name)}</div>
      <div class="xs muted"><span class="ticker">${esc(p.ticker)}</span> · ${esc(TYPE[p.type] || p.type)} · ${esc(p.sector)}</div></div></div></td>
    <td class="num">${qty(p.quantity)}</td><td class="num">${money(p.avg_price, p.currency)}</td>
    <td class="num">${p.price == null ? '<span class="badge amber">sin precio</span>' : money(p.price, p.currency)}<div class="xs muted" title="${esc(p.quote_source || "")}">${p.quote_ts ? dt(p.quote_ts, true) : ""}</div></td>
    <td class="num">${eur(p.cost_eur)}</td><td class="num">${eur(p.market_value_eur)}</td><td class="num ${cls(p.pnl_eur)}">${eur(p.pnl_eur)}</td>
    <td class="num ${cls(p.pnl_pct)}">${pct(p.pnl_pct, 2, true)}</td><td class="num ${cls(p.day_change_pct)}">${pct(p.day_change_pct, 2, true)}</td>
    <td class="num"><div class="row" style="justify-content:flex-end;gap:8px"><div class="bar" style="width:60px"><i style="width:${Math.min((p.weight || 0) * 100, 100)}%"></i></div>${pct(p.weight, 1)}</div></td></tr>`;
  const tbl = view.querySelector("#tbl");
  const st = sortTable(tbl, P, render, "market_value_eur");
  // un solo manejador para toda la tabla: sigue funcionando después de reordenar o filtrar
  const bind = () => {};
  tbl.addEventListener("click", (e) => { if (e.target.closest("th,a,button")) return; const tr = e.target.closest("tr[data-t]"); if (tr) location.hash = "#/activo/" + encodeURIComponent(tr.dataset.t); });
  const filter = () => {
    const q = view.querySelector("#q").value.toLowerCase(), sec = view.querySelector("#f-sector").value, ty = view.querySelector("#f-type").value, pl = view.querySelector("#f-pnl").value;
    st.setRows(P.filter((p) => (!q || p.name.toLowerCase().includes(q) || p.ticker.toLowerCase().includes(q)) && (!sec || p.sector === sec) && (!ty || p.type === ty)
      && (!pl || (pl === "g" ? (p.pnl_eur || 0) > 0 : (p.pnl_eur || 0) < 0)))); bind(); };
  ["#q", "#f-sector", "#f-type", "#f-pnl"].forEach((s) => view.querySelector(s).addEventListener("input", filter));
  for (const k of ["ticker", "sector", "country", "currency", "type"]) {
    const items = d.groups[k].map((g) => ({ ...g, label: k === "type" ? (TYPE[g.label] || g.label) : g.label }));
    donut(view.querySelector("#g-" + k), items);
  }
}
