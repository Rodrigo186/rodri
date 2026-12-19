import { api, state, esc, pct, num, money, dt, ago, logo, busy, toast, emptyState, TYPE, chart, axis, cssVar } from "../core.js";

// ------------------------------------------------------------------ utilidades
function spark(vals, up) {
  const v = (vals || []).filter((x) => x != null);
  if (v.length < 2) return "";
  const w = 120, h = 34, mn = Math.min(...v), mx = Math.max(...v), r = mx - mn || 1;
  const pts = v.map((x, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(h - 2 - (x - mn) / r * (h - 4)).toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="var(${up ? "--accent" : "--neg"})" stroke-width="1.6"/></svg>`;
}
const NOCCY = new Set(["indices", "sectores_idx"]);
const fmtPrice = (x, kind) => {
  if (x.price == null) return "n/d";
  if (x.region === "tipo") return num(x.price, 2) + " %";
  const n = num(x.price, x.price >= 1000 ? 0 : x.price < 5 ? 4 : 2);
  if (NOCCY.has(kind) || x.region === "divisa") return n + (kind === "indices" ? ' <span class="xs muted">pts</span>' : "");
  return n + (x.currency ? " " + (x.currency === "EUR" ? "€" : esc(x.currency)) : "");
};
const chg = (v) => `<span class="${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${pct(v, 2, true)}</span>`;
const sma = (a, n) => a.map((_, i) => i < n - 1 ? null : a.slice(i - n + 1, i + 1).reduce((s, x) => s + x, 0) / n);
function boll(a, n = 20, k = 2) {
  const m = sma(a, n);
  return a.map((_, i) => { if (m[i] == null) return [null, null]; const sl = a.slice(i - n + 1, i + 1); const sd = Math.sqrt(sl.reduce((s, x) => s + (x - m[i]) ** 2, 0) / n); return [m[i] + k * sd, m[i] - k * sd]; });
}
function rsi(a, n = 14) {
  const out = Array(a.length).fill(null); if (a.length <= n) return out;
  let g = 0, l = 0;
  for (let i = 1; i <= n; i++) { const d = a[i] - a[i - 1]; d > 0 ? g += d : l -= d; }
  g /= n; l /= n; out[n] = l === 0 ? 100 : 100 - 100 / (1 + g / l);
  for (let i = n + 1; i < a.length; i++) { const d = a[i] - a[i - 1]; g = (g * (n - 1) + Math.max(d, 0)) / n; l = (l * (n - 1) + Math.max(-d, 0)) / n; out[i] = l === 0 ? 100 : 100 - 100 / (1 + g / l); }
  return out;
}
const PERIODS = [["1d", "1D"], ["5d", "5D"], ["1m", "1M"], ["3m", "3M"], ["6m", "6M"], ["ytd", "Año"], ["1y", "1A"], ["5y", "5A"], ["max", "Máx"]];
const IND = [["sma20", "MM 20"], ["sma50", "MM 50"], ["sma200", "MM 200"], ["bb", "Bollinger"], ["vol", "Volumen"], ["rsi", "RSI"]];
const LS = "rim.terminal";
const load = () => { try { return { sym: "^GSPC", name: "S&P 500", period: "6m", tab: "indices", style: "candle", ind: { sma50: true, vol: true }, ...JSON.parse(localStorage.getItem(LS) || "{}") }; } catch (e) { return {}; } };

function heat(items) {
  const col = (v) => { if (v == null) return "var(--surface-2)"; const a = Math.min(Math.abs(v) / 0.025, 1) * 0.55 + 0.08;
    return v >= 0 ? `color-mix(in srgb, var(--accent) ${Math.round(a * 100)}%, var(--surface))` : `color-mix(in srgb, var(--neg) ${Math.round(a * 100)}%, var(--surface))`; };
  return `<div class="heat">${items.map((x) => `<div class="heat-cell click" data-sym="${esc(x.symbol)}" data-name="${esc(x.name)}" style="background:${col(x.day_pct)}" title="${esc(x.symbol)} · ${esc(x.name)}">
    <div class="nm">${esc(x.name)}</div><div class="v num">${pct(x.day_pct, 2, true)}</div><div class="xs">1 mes ${pct(x.month_pct, 1, true)}</div></div>`).join("")}</div>`;
}

// ------------------------------------------------------------------ página
export default async function (view, _arg, alive) {
  const d = await api("/market");
  if (!alive()) return;
  const st = load(); const save = () => localStorage.setItem(LS, JSON.stringify(st));
  const g = Object.fromEntries(d.groups.map((x) => [x.key, x]));
  const tabs = (d.tabs || []).filter(([k]) => g[k]);
  const mv = d.movers;
  const strip = (g.indices ? g.indices.items : []).filter((x) => x.symbol !== "^VIX");
  view.innerHTML = `<div class="page-head"><div><h1>Mercado</h1>
      <div class="sub">${d.ts ? `Datos de ${esc(d.source)} a las ${dt(d.ts, true)} (${esc(ago(d.ts))})${d.live ? "" : " · <b>sin conexión: última copia guardada</b>"} · pueden ir con unos 15 minutos de retraso.` : (d.offline ? (state.demo ? "Modo demostración: el mercado en vivo no se consulta. Con tus datos reales aquí verás índices, sectores y divisas." : "Modo sin conexión activo: no se consulta el mercado.") : "Sin datos de mercado: comprueba la conexión a Internet.")}</div></div>
    <div class="actions"><button class="btn" id="mk-refresh">Actualizar</button><a class="btn primary" href="#/portafolio">Ir a mi portafolio</a></div></div>
  ${d.errors && d.errors.length && !d.offline ? `<div class="notice warn small" style="margin-bottom:14px">${d.errors.map(esc).join(" · ")}</div>` : ""}
  <div class="tape">${strip.map((x) => `<button class="tape-i" data-sym="${esc(x.symbol)}" data-name="${esc(x.name)}"><span class="nm">${esc(x.name)}</span><span class="num">${fmtPrice(x, "indices")}</span>${chg(x.day_pct)}</button>`).join("")}</div>
  <div class="term">
    <div class="card term-chart">
      <div class="term-head">
        <div class="term-title"><div id="t-name" class="nm">—</div><div id="t-meta" class="xs muted"></div></div>
        <div class="term-px"><div id="t-px" class="px num">—</div><div id="t-chg" class="small"></div></div>
      </div>
      <div class="term-tools">
        <div class="tabs sm" id="t-per">${PERIODS.map(([k, l]) => `<button data-p="${k}" class="${k === st.period ? "on" : ""}">${l}</button>`).join("")}</div>
        <div class="tabs sm" id="t-style"><button data-s="candle" class="${st.style === "candle" ? "on" : ""}">Velas</button><button data-s="line" class="${st.style === "line" ? "on" : ""}">Línea</button></div>
        <div class="chips" id="t-ind">${IND.map(([k, l]) => `<button class="chip ${st.ind[k] ? "on" : ""}" data-k="${k}">${l}</button>`).join("")}</div>
        <span style="flex:1"></span><span id="t-open"></span>
      </div>
      <div id="t-chart" class="chart term-canvas"></div>
      <div class="xs muted" id="t-foot" style="margin-top:6px"></div>
    </div>
    <div class="card term-list">
      <div class="tabs sm scroll-x" id="w-tabs">${tabs.map(([k, l]) => `<button data-tab="${k}" class="${k === st.tab ? "on" : ""}">${esc(l)}</button>`).join("")}</div>
      <div class="wl-head xs muted"><span>Símbolo</span><span class="num">Último</span><span class="num">Hoy</span></div>
      <div id="w-list" class="wl"></div>
    </div>
  </div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Buscar cualquier acción, ETF o fondo</h2><div class="right"><span class="small muted">Bolsas de todo el mundo (Yahoo Finance)</span></div></div>
    <form id="mk-s" class="row" style="gap:8px"><input id="mk-q" style="flex:1" placeholder="Empresa, ticker o ISIN… p. ej. Iberdrola, NVDA, CaixaBank, S&P 500 ETF" autocomplete="off"><button class="btn primary">Buscar</button></form>
    <div class="xs muted" style="margin-top:6px">Si un valor no aparece, escribe su ticker con el sufijo de su bolsa: .MC Madrid, .DE Xetra, .PA París, .AS Ámsterdam, .MI Milán, .L Londres (p. ej. ITX.MC).</div>
    <div id="mk-res" style="margin-top:10px"></div></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><div class="card-head"><h2>${esc(g.sectores.title)}</h2><div class="right"><span class="small muted">Color = variación de hoy · clic para ver el gráfico</span></div></div>${heat(g.sectores.items)}</div>
    <div class="card"><div class="card-head"><h2>Tu universo hoy</h2><div class="right"><a class="link small" href="#/oportunidades">Ver oportunidades</a></div></div>
      ${mv.count ? `<div class="grid g2"><div><h4>Mayores subidas</h4>${list(mv.gainers)}</div><div><h4>Mayores caídas</h4>${list(mv.losers)}</div></div>
        <div class="xs muted" style="margin-top:8px">Cartera y valores en investigación (${mv.count}), con las cotizaciones de la última sincronización.</div>`
        : emptyState("Sin cotizaciones todavía", "Pulsa «Sincronizar» en la barra superior.")}</div>
  </div>
  <div class="xs muted" style="margin-top:10px">Información de mercado para investigación; no es una recomendación. El análisis técnico (medias, Bollinger, RSI) tiene una capacidad predictiva limitada.</div>`;

  // ---------- lista de mercados
  const wl = view.querySelector("#w-list");
  const renderList = () => {
    const grp = g[st.tab] || g.indices;
    wl.innerHTML = grp.items.map((x) => `<button class="wl-row ${x.symbol === st.sym ? "on" : ""}" data-sym="${esc(x.symbol)}" data-name="${esc(x.name)}">
      <span class="wl-nm"><b>${esc(x.name)}</b><span class="xs muted">${esc(x.symbol)}</span></span>
      <span class="num">${fmtPrice(x, st.tab)}</span><span class="num">${chg(x.day_pct)}</span></button>`).join("");
  };
  renderList();
  view.querySelectorAll("#w-tabs button").forEach((b) => b.onclick = () => { st.tab = b.dataset.tab; save();
    view.querySelectorAll("#w-tabs button").forEach((x) => x.classList.toggle("on", x === b)); renderList(); });
  view.addEventListener("click", (e) => { const el = e.target.closest("[data-sym]"); if (!el || !view.contains(el)) return; select(el.dataset.sym, el.dataset.name); });

  // ---------- gráfico
  let c = null, last = null, seq = 0;
  const el = view.querySelector("#t-chart");
  async function select(sym, name) {
    st.sym = sym; st.name = name || sym; save();
    wl.querySelectorAll(".wl-row").forEach((r) => r.classList.toggle("on", r.dataset.sym === sym));
    await draw(true);
    if (window.innerWidth < 900) view.querySelector(".term-chart").scrollIntoView({ behavior: "smooth" });
  }
  async function draw(fetch = true) {
    const my = ++seq;
    if (fetch) {
      view.querySelector("#t-name").textContent = st.name || st.sym;
      view.querySelector("#t-meta").textContent = "Cargando…";
      try { last = await api(`/market/chart?symbol=${encodeURIComponent(st.sym)}&period=${st.period}`); }
      catch (e) { if (my !== seq || !alive()) return; last = null; view.querySelector("#t-meta").textContent = "No disponible: " + e.message; if (c) { c.dispose(); c = null; } el.innerHTML = emptyState("Sin gráfico", "Yahoo Finance no devolvió datos para este símbolo o periodo."); c = null; return; }
      if (my !== seq || !alive()) return;
      if (last && last.available === false) { view.querySelector("#t-meta").textContent = last.reason; if (c) { c.dispose(); c = null; } el.innerHTML = emptyState("Sin gráfico", last.reason); last = null; return; }
    }
    const x = last; if (!x) return;
    const intraday = ["1d", "5d", "1m"].includes(x.period);
    const isIdx = x.symbol.startsWith("^") || x.type === "INDEX";
    const ccy = isIdx || x.symbol.endsWith("=X") ? "" : (x.currency === "EUR" ? " €" : x.currency ? " " + x.currency : "");
    view.querySelector("#t-name").textContent = (st.name && st.name !== x.symbol ? st.name : x.name);
    view.querySelector("#t-meta").textContent = `${x.symbol} · ${x.exchange || ""}${x.currency ? " · " + x.currency : ""} · velas de ${{ "5m": "5 min", "15m": "15 min", "1h": "1 hora", "1d": "1 día", "1wk": "1 semana", "1mo": "1 mes" }[x.interval] || x.interval}`;
    view.querySelector("#t-px").innerHTML = x.price != null ? num(x.price, x.price >= 1000 ? 2 : x.price < 5 ? 4 : 2) + `<span class="small muted">${esc(ccy)}</span>` : "n/d";
    view.querySelector("#t-chg").innerHTML = `${chg(x.period_change_pct)} <span class="muted">${{ "1d": "hoy", "5d": "5 días", "1m": "1 mes", "3m": "3 meses", "6m": "6 meses", ytd: "en el año", "1y": "1 año", "5y": "5 años", max: "desde el inicio" }[x.period]}</span>`
      + (x.high_52w ? `<div class="xs muted">52 sem.: ${num(x.low_52w)} – ${num(x.high_52w)}</div>` : "");
    view.querySelector("#t-foot").textContent = `Fuente: ${x.source} · descargado ${dt(x.ts, true)} · ${x.candles.length} velas. Puede ir con retraso.`;
    const openable = ["EQUITY", "ETF", "MUTUALFUND"].includes(x.type);
    view.querySelector("#t-open").innerHTML = openable ? `<button class="btn sm" id="t-open-b">Abrir ficha y análisis</button>` : "";
    if (openable) view.querySelector("#t-open-b").onclick = (e) => busy(e.currentTarget, async () => {
      const o = await api("/market/open", { method: "POST", body: { symbol: x.symbol, name: x.name, type: x.type === "ETF" ? "etf" : x.type === "MUTUALFUND" ? "fund" : "stock" } });
      location.hash = "#/activo/" + encodeURIComponent(o.ticker); }).catch(() => {});
    if (!x.candles.length) { if (c) { c.dispose(); c = null; } el.innerHTML = emptyState("Sin velas", "No hay datos para este periodo."); c = null; return; }

    const fmtT = (ms) => { const dd = new Date(ms); return intraday
      ? dd.toLocaleString("es-ES", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })
      : dd.toLocaleDateString("es-ES", { day: "2-digit", month: "short", year: "2-digit" }); };
    const cat = x.candles.map((k) => fmtT(k[0]));
    const close = x.candles.map((k) => k[2]);
    const up = cssVar("--accent"), down = cssVar("--neg");
    const hasVol = st.ind.vol && x.candles.some((k) => k[5] > 0), hasRsi = st.ind.rsi;
    const grids = [], xA = [], yA = [], series = [];
    const H = el.clientHeight || 460;
    let top = 28, mainH = H - top - 34 - (hasVol ? 82 : 0) - (hasRsi ? 96 : 0);
    grids.push({ left: 8, right: 64, top, height: mainH });
    let y2 = top + mainH;
    if (hasVol) { grids.push({ left: 8, right: 64, top: y2 + 20, height: 58 }); y2 += 78; }
    if (hasRsi) { grids.push({ left: 8, right: 64, top: y2 + 18, height: 72 }); y2 += 90; }
    grids.forEach((_, i) => {
      xA.push({ type: "category", data: cat, gridIndex: i, boundaryGap: true, ...axis({ splitLine: { show: false } }), axisLabel: { show: i === grids.length - 1, color: cssVar("--chart-axis"), fontSize: 11, hideOverlap: true },
        axisPointer: { label: { show: i === grids.length - 1 } } });
    });
    yA.push({ scale: true, position: "right", gridIndex: 0, ...axis(), axisLabel: { color: cssVar("--chart-axis"), fontSize: 11, formatter: (v) => num(v, v >= 1000 ? 0 : 2) } });
    series.push(st.style === "line"
      ? { name: x.symbol, type: "line", data: close, showSymbol: false, lineStyle: { width: 1.8, color: up }, itemStyle: { color: up },
          areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: cssVar("--accent-soft") }, { offset: 1, color: "rgba(0,0,0,0)" }]) } }
      : { name: x.symbol, type: "candlestick", data: x.candles.map((k) => [k[1], k[2], k[3], k[4]]),
          itemStyle: { color: up, color0: down, borderColor: up, borderColor0: down } });
    const line = (name, data, color, dash) => ({ name, type: "line", data: data.map((v) => v == null ? null : +v.toFixed(4)), showSymbol: false, xAxisIndex: 0, yAxisIndex: 0,
      lineStyle: { width: 1.3, color, type: dash ? "dashed" : "solid" }, itemStyle: { color }, emphasis: { disabled: true } });
    if (st.ind.sma20) series.push(line("MM 20", sma(close, 20), "#d9a441"));
    if (st.ind.sma50) series.push(line("MM 50", sma(close, 50), "#5b8def"));
    if (st.ind.sma200) series.push(line("MM 200", sma(close, 200), "#b06ad9"));
    if (st.ind.bb) { const b = boll(close); series.push(line("Bollinger", b.map((v) => v[0]), cssVar("--muted"), true), line("Bollinger", b.map((v) => v[1]), cssVar("--muted"), true)); }
    let gi = 1;
    if (hasVol) {
      yA.push({ scale: true, gridIndex: gi, position: "right", ...axis({ splitLine: { show: false } }), axisLabel: { color: cssVar("--chart-axis"), fontSize: 10, formatter: (v) => v >= 1e6 ? (v / 1e6).toFixed(0) + " M" : v >= 1e3 ? (v / 1e3).toFixed(0) + " k" : v }, splitNumber: 2 });
      series.push({ name: "Volumen", type: "bar", xAxisIndex: gi, yAxisIndex: gi, data: x.candles.map((k) => ({ value: k[5], itemStyle: { color: k[2] >= k[1] ? cssVar("--accent-line") : "color-mix(in srgb, " + down + " 35%, transparent)" } })) });
      gi++;
    }
    if (hasRsi) {
      yA.push({ min: 0, max: 100, gridIndex: gi, position: "right", interval: 50, ...axis(), axisLabel: { color: cssVar("--chart-axis"), fontSize: 10 } });
      series.push({ name: "RSI 14", type: "line", xAxisIndex: gi, yAxisIndex: gi, data: rsi(close).map((v) => v == null ? null : +v.toFixed(1)), showSymbol: false, lineStyle: { width: 1.3, color: "#b06ad9" },
        markLine: { silent: true, symbol: "none", lineStyle: { color: cssVar("--muted"), type: "dashed" }, label: { show: false }, data: [{ yAxis: 70 }, { yAxis: 30 }] } });
    }
    const opt = {
      animation: false, legend: { top: 0, left: 6, textStyle: { color: cssVar("--text-2"), fontSize: 11 }, data: series.filter((s) => s.name.startsWith("MM") || s.name === "Bollinger").map((s) => s.name).filter((n, i, a) => a.indexOf(n) === i), icon: "roundRect", itemWidth: 12, itemHeight: 3 },
      grid: grids, xAxis: xA, yAxis: yA, series,
      axisPointer: { link: [{ xAxisIndex: "all" }], label: { backgroundColor: cssVar("--surface-3"), color: cssVar("--text") } },
      tooltip: { trigger: "axis", axisPointer: { type: "cross" }, formatter: (ps) => {
        const i = ps[0].dataIndex, k = x.candles[i]; const f = (v) => num(v, v >= 1000 ? 2 : v < 5 ? 4 : 2);
        return `<b>${esc(cat[i])}</b><br>Apertura ${f(k[1])} · Máx. ${f(k[4])}<br>Mín. ${f(k[3])} · Cierre <b>${f(k[2])}</b>` + (k[5] ? `<br>Volumen ${num(k[5], 0)}` : "")
          + ps.filter((p) => p.seriesName.startsWith("MM") || p.seriesName === "RSI 14").map((p) => `<br>${esc(p.seriesName)}: ${p.value == null ? "—" : num(p.value, 2)}`).join(""); } },
      dataZoom: [{ type: "inside", xAxisIndex: grids.map((_, i) => i), start: 0, end: 100 }],
    };
    if (c) { c.setOption(opt, true); } else { el.innerHTML = ""; c = chart(el, opt); }
  }
  view.querySelectorAll("#t-per button").forEach((b) => b.onclick = () => { st.period = b.dataset.p; save();
    view.querySelectorAll("#t-per button").forEach((x) => x.classList.toggle("on", x === b)); draw(true); });
  view.querySelectorAll("#t-style button").forEach((b) => b.onclick = () => { st.style = b.dataset.s; save();
    view.querySelectorAll("#t-style button").forEach((x) => x.classList.toggle("on", x === b)); draw(false); });
  view.querySelectorAll("#t-ind button").forEach((b) => b.onclick = () => { st.ind[b.dataset.k] = !st.ind[b.dataset.k]; save(); b.classList.toggle("on", !!st.ind[b.dataset.k]); draw(false); });
  draw(true);

  // ---------- acciones
  view.querySelector("#mk-refresh").onclick = (e) => busy(e.currentTarget, async () => { await api("/market?refresh=true"); window.dispatchEvent(new HashChangeEvent("hashchange")); }).catch(() => {});
  const res = view.querySelector("#mk-res");
  view.querySelector("#mk-s").onsubmit = (e) => { e.preventDefault(); const q = view.querySelector("#mk-q").value.trim(); if (!q) return;
    busy(e.submitter || view.querySelector("#mk-s button"), async () => {
      const r = await api("/market/search?q=" + encodeURIComponent(q));
      res.innerHTML = r.results.length ? `<div class="list">${r.results.map((x, i) => `<div class="list-item">${logo(x.symbol, x.name)}
        <div style="flex:1;min-width:0"><div class="nm"><b>${esc(x.name)}</b></div><div class="xs muted"><span class="ticker">${esc(x.symbol)}</span> · ${esc(TYPE[x.type] || x.type)} · ${esc(x.exchange || "")}${x.sector ? " · " + esc(x.sector) : ""}</div></div>
        <button class="btn ghost sm" data-chart="${i}">Ver gráfico</button>${x.type !== "index" ? `<button class="btn sm" data-open="${i}">Abrir ficha</button>` : ""}</div>`).join("")}</div>` : emptyState("Sin resultados", "Prueba con otro nombre o ticker.");
      res.querySelectorAll("[data-chart]").forEach((b) => b.onclick = () => { const x = r.results[+b.dataset.chart]; select(x.symbol, x.name); view.querySelector(".term").scrollIntoView({ behavior: "smooth" }); });
      res.querySelectorAll("[data-open]").forEach((b) => b.onclick = () => busy(b, async () => {
        const o = await api("/market/open", { method: "POST", body: r.results[+b.dataset.open] });
        location.hash = "#/activo/" + encodeURIComponent(o.ticker); }).catch(() => {}));
    }).catch(() => {}); };
  view.querySelectorAll("[data-t]").forEach((x) => x.onclick = () => location.hash = "#/activo/" + encodeURIComponent(x.dataset.t));
}

function list(rows) {
  if (!rows.length) return '<div class="small muted">—</div>';
  return `<div class="list">${rows.map((r) => `<div class="list-item click" data-t="${esc(r.ticker)}">${logo(r.ticker, r.name)}
    <div style="flex:1;min-width:0"><div class="nm" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.name || r.ticker)}</div><div class="xs muted">${esc(r.ticker)} · ${money(r.price, r.currency)}</div></div>
    <div class="num ${r.day_pct > 0 ? "pos" : "neg"}">${pct(r.day_pct, 2, true)}</div></div>`).join("")}</div>`;
}
