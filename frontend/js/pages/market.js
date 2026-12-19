import { api, esc, pct, num, money, dt, ago, logo, busy, toast, emptyState, TYPE } from "../core.js";

// Mini gráfico SVG (ligero) para cada tarjeta
function spark(vals, up) {
  const v = (vals || []).filter((x) => x != null);
  if (v.length < 2) return "";
  const w = 120, h = 34, mn = Math.min(...v), mx = Math.max(...v), r = mx - mn || 1;
  const pts = v.map((x, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(h - 2 - (x - mn) / r * (h - 4)).toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="var(${up ? "--accent" : "--neg"})" stroke-width="1.6"/></svg>`;
}
const fmtPrice = (x, kind) => {
  if (x.price == null) return "n/d";
  if (x.region === "tipo") return num(x.price, 2) + " %";
  const n = num(x.price, x.price >= 1000 ? 0 : 2);
  if (kind === "indices" || x.region === "divisa") return n + (kind === "indices" ? ' <span class="xs muted">puntos</span>' : "");
  return n + (x.currency ? " " + (x.currency === "EUR" ? "€" : esc(x.currency)) : "");
};
const chg = (v) => `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${pct(v, 2, true)}</span>`;

function tiles(items, kind) {
  return `<div class="mkt-grid">${items.map((x) => `<div class="mkt-tile" title="${esc(x.symbol)}">
    <div class="row" style="justify-content:space-between;gap:6px"><div class="nm">${esc(x.name)}</div><div class="xs muted">${esc(x.region && !["divisa", "tipo", "materia prima"].includes(x.region) ? x.region : "")}</div></div>
    <div class="px num">${fmtPrice(x, kind)}</div>
    <div class="small">${chg(x.day_pct)} hoy · <span class="muted">1 mes</span> ${chg(x.month_pct)}</div>
    ${spark(x.spark, (x.month_pct || 0) >= 0)}</div>`).join("")}</div>`;
}

function heat(items) {
  const col = (v) => { if (v == null) return "var(--surface-2)"; const a = Math.min(Math.abs(v) / 0.025, 1) * 0.55 + 0.08;
    return v >= 0 ? `color-mix(in srgb, var(--accent) ${Math.round(a * 100)}%, var(--surface))` : `color-mix(in srgb, var(--neg) ${Math.round(a * 100)}%, var(--surface))`; };
  return `<div class="heat">${items.map((x) => `<div class="heat-cell" style="background:${col(x.day_pct)}" title="${esc(x.symbol)} · ${esc(x.name)}">
    <div class="nm">${esc(x.name)}</div><div class="v num">${pct(x.day_pct, 2, true)}</div><div class="xs">1 mes ${pct(x.month_pct, 1, true)}</div></div>`).join("")}</div>`;
}

export default async function (view, _arg, alive) {
  const d = await api("/market");
  if (!alive()) return;
  const g = Object.fromEntries(d.groups.map((x) => [x.key, x]));
  const mv = d.movers;
  view.innerHTML = `<div class="page-head"><div><h1>Mercado</h1>
      <div class="sub">${d.ts ? `Datos de ${esc(d.source)} a las ${dt(d.ts, true)} (${esc(ago(d.ts))})${d.live ? "" : " · <b>sin conexión: última copia guardada</b>"} · pueden ir con unos 15 minutos de retraso.` : "Sin datos de mercado: comprueba la conexión a Internet."}</div></div>
    <div class="actions"><button class="btn" id="mk-refresh">Actualizar</button><a class="btn primary" href="#/portafolio">Ir a mi portafolio</a></div></div>
  ${d.errors && d.errors.length ? `<div class="notice warn small" style="margin-bottom:14px">${d.errors.map(esc).join(" · ")}</div>` : ""}
  <div class="card"><div class="card-head"><h2>Buscar cualquier acción, ETF o fondo</h2><div class="right"><span class="small muted">Bolsas de todo el mundo (Yahoo Finance)</span></div></div>
    <form id="mk-s" class="row" style="gap:8px"><input id="mk-q" style="flex:1" placeholder="Empresa, ticker o ISIN… p. ej. Iberdrola, NVDA, Santander, S&P 500 ETF" autocomplete="off"><button class="btn primary">Buscar</button></form>
    <div class="xs muted" style="margin-top:6px">Si un valor no aparece, escribe su ticker con el sufijo de su bolsa: .MC Madrid, .DE Xetra, .PA París, .AS Ámsterdam, .MI Milán, .L Londres (p. ej. ITX.MC).</div>
    <div id="mk-res" style="margin-top:10px"></div></div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>${esc(g.indices.title)}</h2></div>${tiles(g.indices.items, "indices")}</div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>${esc(g.sectores.title)}</h2><div class="right"><span class="small muted">Color = variación de hoy</span></div></div>${heat(g.sectores.items)}</div>
    <div class="card"><div class="card-head"><h2>Tu universo hoy</h2><div class="right"><a class="link small" href="#/oportunidades">Ver oportunidades</a></div></div>
      ${mv.count ? `<div class="grid g2"><div><h4>Mayores subidas</h4>${list(mv.gainers)}</div><div><h4>Mayores caídas</h4>${list(mv.losers)}</div></div>
        <div class="xs muted" style="margin-top:8px">Cartera y valores en investigación (${mv.count}), con las cotizaciones de la última sincronización.</div>`
        : emptyState("Sin cotizaciones todavía", "Pulsa «Sincronizar» en la barra superior.")}</div>
  </div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>${esc(g.macro.title)}</h2></div>${tiles(g.macro.items, "macro")}</div>
  <div class="xs muted" style="margin-top:10px">Información de mercado para investigación; no es una recomendación. Variación «1 mes» respecto al cierre de hace aproximadamente un mes.</div>`;

  view.querySelectorAll("[data-t]").forEach((el) => el.onclick = () => location.hash = "#/activo/" + encodeURIComponent(el.dataset.t));
  view.querySelector("#mk-refresh").onclick = (e) => busy(e.currentTarget, async () => { await api("/market?refresh=true"); window.dispatchEvent(new HashChangeEvent("hashchange")); }).catch(() => {});
  const res = view.querySelector("#mk-res");
  view.querySelector("#mk-s").onsubmit = (e) => { e.preventDefault(); const q = view.querySelector("#mk-q").value.trim(); if (!q) return;
    busy(e.submitter || view.querySelector("#mk-s button"), async () => {
      const r = await api("/market/search?q=" + encodeURIComponent(q));
      res.innerHTML = r.results.length ? `<div class="list">${r.results.map((x, i) => `<div class="list-item click" data-i="${i}">${logo(x.symbol, x.name)}
        <div style="flex:1"><div class="nm"><b>${esc(x.name)}</b></div><div class="xs muted"><span class="ticker">${esc(x.symbol)}</span> · ${esc(TYPE[x.type] || x.type)} · ${esc(x.exchange || "")}${x.sector ? " · " + esc(x.sector) : ""}</div></div>
        <button class="btn sm">Abrir ficha</button></div>`).join("")}</div>` : emptyState("Sin resultados", "Prueba con otro nombre o ticker.");
      res.querySelectorAll("[data-i]").forEach((el) => el.onclick = () => busy(el.querySelector("button"), async () => {
        const x = r.results[+el.dataset.i];
        const o = await api("/market/open", { method: "POST", body: x });
        location.hash = "#/activo/" + encodeURIComponent(o.ticker); }).catch(() => {}));
    }).catch(() => {}); };
}

function list(rows) {
  if (!rows.length) return '<div class="small muted">—</div>';
  return `<div class="list">${rows.map((r) => `<div class="list-item click" data-t="${esc(r.ticker)}">${logo(r.ticker, r.name)}
    <div style="flex:1;min-width:0"><div class="nm" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.name || r.ticker)}</div><div class="xs muted">${esc(r.ticker)} · ${money(r.price, r.currency)}</div></div>
    <div class="num ${r.day_pct > 0 ? "pos" : "neg"}">${pct(r.day_pct, 2, true)}</div></div>`).join("")}</div>`;
}
