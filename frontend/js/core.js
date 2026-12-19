// Utilidades comunes: API, formato es-ES, escape HTML, modales, avisos, gráficos y Markdown seguro.
export const state = { csrf: null, user: null, demo: false, charts: [] };

export async function api(path, opts = {}) {
  const o = { method: opts.method || "GET", headers: { "Accept": "application/json" }, credentials: "same-origin" };
  if (opts.body !== undefined) { o.headers["Content-Type"] = "application/json"; o.body = JSON.stringify(opts.body); }
  if (o.method !== "GET" && state.csrf) o.headers["X-CSRF-Token"] = state.csrf;
  const r = await fetch("/api" + path, o);
  if (r.status === 401 && !path.startsWith("/auth")) { location.hash = "#/login"; throw new Error("Sesión caducada"); }
  const ct = r.headers.get("content-type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((data && data.detail) ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : `Error ${r.status}`);
  return data;
}

export const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nf = (d) => new Intl.NumberFormat("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
export const eur = (v, d = 2) => v == null || isNaN(v) ? "n/d" : nf(d).format(v) + " €";
export const eurK = (v) => v == null ? "n/d" : Math.abs(v) >= 1e6 ? nf(2).format(v / 1e6) + " M€" : Math.abs(v) >= 1e4 ? nf(1).format(v / 1e3) + " k€" : eur(v, 0);
export const num = (v, d = 2) => v == null || isNaN(v) ? "n/d" : nf(d).format(v);
export const qty = (v) => v == null ? "n/d" : new Intl.NumberFormat("es-ES", { maximumFractionDigits: 6 }).format(v);
export const pct = (v, d = 2, sign = false) => v == null || isNaN(v) ? "n/d" : (sign && v > 0 ? "+" : "") + nf(d).format(v * 100) + " %";
export const money = (v, ccy, d = 2) => v == null ? "n/d" : nf(d).format(v) + " " + (ccy === "EUR" ? "€" : esc(ccy || ""));
export const big = (v, unit = "") => { if (v == null) return "n/d"; const a = Math.abs(v);
  const s = a >= 1e12 ? nf(2).format(v / 1e12) + " B" : a >= 1e9 ? nf(2).format(v / 1e9) + " mM" : a >= 1e6 ? nf(1).format(v / 1e6) + " M" : nf(0).format(v);
  return s + (unit ? " " + esc(unit) : ""); };
export const cls = (v) => v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : "";
export const dt = (s, time = false) => { if (!s) return "—"; const d = new Date(s.length === 10 ? s + "T00:00:00" : s.replace(" ", "T"));
  if (isNaN(d)) return esc(s); return d.toLocaleString("es-ES", time ? { dateStyle: "medium", timeStyle: "short" } : { dateStyle: "medium" }); };
export const ago = (s) => { if (!s) return "nunca"; const d = new Date(s.replace(" ", "T") + (/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? "" : "Z"));
  const m = Math.round((Date.now() - d) / 60000); if (m < 1) return "ahora mismo"; if (m < 60) return `hace ${m} min`;
  const h = Math.round(m / 60); if (h < 48) return `hace ${h} h`; return `hace ${Math.round(h / 24)} días`; };
export const SIDE = { buy: "Compra", sell: "Venta" };
export const TYPE = { stock: "Acción", etf: "ETF", fund: "Fondo", index: "Índice" };
export const CASH = { deposit: "Aportación", withdrawal: "Retirada", dividend: "Dividendo", interest: "Interés", fee: "Comisión", tax: "Impuesto", adjustment: "Ajuste" };

export function logo(ticker, name, size = "") {
  const t = String(ticker || "?"); let h = 0; for (const c of t) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const base = String(name || t).replace(/[^A-Za-zÁÉÍÓÚÑáéíóúñ0-9 ]/g, " ").trim().split(/\s+/);
  const ini = (t.replace(/^DEMO-/, "").slice(0, 2) || base.map((w) => w[0]).join("").slice(0, 2)).toUpperCase();
  const hue = 140 + (h % 40) - 20, sat = 8 + (h % 22), light = 22 + (h % 10);
  const dark = document.documentElement.getAttribute("data-theme") !== "light";
  const bg = dark ? `hsl(${hue} ${sat}% ${light}%)` : `hsl(${hue} ${sat}% ${88 - (h % 8)}%)`;
  return `<span class="logo ${size}" style="background:${bg}" title="${esc(name || t)}">${esc(ini)}</span>`;
}

export function toast(msg, err = false) {
  const el = document.createElement("div"); el.className = "toast" + (err ? " err" : ""); el.textContent = msg;
  document.getElementById("toasts").appendChild(el); setTimeout(() => el.remove(), err ? 7000 : 3800);
}

export function modal({ title, body, foot = "", wide = false, onMount }) {
  const bg = document.createElement("div"); bg.className = "modal-bg";
  bg.innerHTML = `<div class="modal ${wide ? "wide" : ""}" role="dialog" aria-modal="true"><div class="modal-head"><h2>${esc(title)}</h2>
    <button class="btn ghost icon-btn" data-close style="margin-left:auto" aria-label="Cerrar">✕</button></div>
    <div class="modal-body">${body}</div>${foot ? `<div class="modal-foot">${foot}</div>` : ""}</div>`;
  const close = () => { bg.remove(); document.removeEventListener("keydown", onKey); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  bg.addEventListener("click", (e) => { if (e.target === bg || e.target.closest("[data-close]")) close(); });
  document.addEventListener("keydown", onKey);
  document.body.appendChild(bg);
  if (onMount) onMount(bg.querySelector(".modal"), close);
  return { el: bg.querySelector(".modal"), close };
}

export function confirmBox(title, text, okLabel = "Confirmar", danger = false) {
  return new Promise((res) => {
    modal({ title, body: `<p>${esc(text)}</p>`, foot: `<button class="btn" data-close>Cancelar</button><button class="btn ${danger ? "danger" : "primary"}" data-ok>${esc(okLabel)}</button>`,
      onMount: (m, close) => { m.querySelector("[data-ok]").onclick = () => { close(); res(true); }; m.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => res(false))); } });
  });
}

export async function busy(btn, fn) {
  if (btn) { btn.disabled = true; btn.classList.add("spin"); }
  try { return await fn(); } catch (e) { toast(e.message, true); throw e; } finally { if (btn) { btn.disabled = false; btn.classList.remove("spin"); } }
}

export const icon = (name) => `<svg viewBox="0 0 24 24">${ICONS[name] || ""}</svg>`;
const ICONS = {
  home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  pie: '<path d="M12 3v9h9A9 9 0 1 1 12 3z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/>',
  news: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h10M7 16h6"/>',
  star: '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
  calc: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 11h2M12 11h2M16 11h0M8 15h2M12 15h2M8 18h2M12 18h2"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>',
  swap: '<path d="M7 7h13l-4-4M17 17H4l4 4"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  chat: '<path d="M4 5h16v11H8l-4 4z"/><path d="M8 9h8M8 12h5"/>',
  doc: '<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  team: '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.5"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M14.5 14.2c3 .2 6.5 1.8 6.5 5.8"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  sync: '<path d="M20 11a8 8 0 0 0-14.3-4.9L4 8M4 4v4h4M4 13a8 8 0 0 0 14.3 4.9L20 16M20 20v-4h-4"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  stop: '<rect x="5" y="5" width="14" height="14" rx="2"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  out: '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l5-5-5-5M15 12H3"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  ext: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9S9.5 5.5 12 3z"/>',
};

// ---------- tablas ordenables y filtrables
export function sortTable(table, rows, render, defaultKey, defaultDesc = true) {
  let key = defaultKey, desc = defaultDesc;
  const draw = () => {
    const sorted = [...rows].sort((a, b) => { const x = a[key], y = b[key];
      if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1;
      return (typeof x === "string" ? x.localeCompare(y, "es") : x - y) * (desc ? -1 : 1); });
    table.querySelector("tbody").innerHTML = sorted.map(render).join("") || `<tr><td colspan="20"><div class="empty">Sin resultados</div></td></tr>`;
    table.querySelectorAll("th[data-k]").forEach((th) => { th.classList.toggle("sorted", th.dataset.k === key); th.classList.toggle("asc", th.dataset.k === key && !desc); });
  };
  table.querySelectorAll("th[data-k]").forEach((th) => { th.classList.add("sortable"); th.onclick = () => { if (key === th.dataset.k) desc = !desc; else { key = th.dataset.k; desc = true; } draw(); }; });
  draw();
  return { setRows: (r) => { rows = r; draw(); } };
}

// ---------- gráficos (ECharts)
export function cssVar(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
export const PALETTE = () => [cssVar("--accent"), "#8b9690", "#5f6b65", "#c7cec9", "#3c4a43", "#a9d6bd", "#6f8f7e", "#d9dedb", "#2a3530", "#97a39c"];
export function chart(el, option) {
  if (!el || !window.echarts) return null;
  const c = echarts.init(el, null, { renderer: "canvas", locale: "ES" });
  const base = { animationDuration: 600, animationEasing: "cubicOut", textStyle: { fontFamily: "Inter, system-ui", color: cssVar("--text-2") },
    color: PALETTE(), tooltip: { backgroundColor: cssVar("--surface-3"), borderColor: cssVar("--border-2"), textStyle: { color: cssVar("--text"), fontSize: 12 }, confine: true } };
  const set = c.setOption.bind(c);
  c.setOption = (o, ...rest) => set(esAxes(o), ...rest);   // también en las actualizaciones posteriores del gráfico
  c.setOption({ ...base, ...option, tooltip: { ...base.tooltip, ...(option.tooltip || {}) } });
  state.charts.push(c);
  return c;
}
// Los ejes numéricos se rotulan con formato español (15.000 y no 15,000) salvo que el gráfico fije su propio formato.
function esAxes(o) {
  for (const ax of [].concat(o.yAxis || [], o.xAxis || [])) {
    if (ax && ax.type === "value" && !(ax.axisLabel && ax.axisLabel.formatter))
      ax.axisLabel = { ...(ax.axisLabel || {}), formatter: (v) => typeof v === "number" ? v.toLocaleString("es-ES", { maximumFractionDigits: 4 }) : v };
  }
  return o;
}
export function axis(extra = {}) {
  return { axisLine: { lineStyle: { color: cssVar("--border-2") } }, axisLabel: { color: cssVar("--chart-axis"), fontSize: 11 },
    splitLine: { lineStyle: { color: cssVar("--chart-grid") } }, axisTick: { show: false }, ...extra };
}
export function donut(el, items, valueKey = "value_eur", labelKey = "label") {
  // Leyenda a la derecha solo si el contenedor es claramente apaisado; si no, debajo (evita recortes en tarjetas estrechas)
  const wide = el.clientWidth > 1.5 * (el.clientHeight || 1);
  const legend = wide ? { type: "scroll", orient: "vertical", right: 0, top: "middle" } : { type: "scroll", orient: "horizontal", left: "center", bottom: 0 };
  return chart(el, { tooltip: { trigger: "item", formatter: (p) => `${esc(p.name)}<br><b>${eur(p.value)}</b> · ${num(p.percent, 1)} %` },
    legend: { ...legend, textStyle: { color: cssVar("--text-2"), fontSize: 11.5 }, icon: "circle", itemWidth: 8 },
    series: [{ type: "pie", radius: wide ? ["56%", "80%"] : ["46%", "68%"], center: wide ? ["34%", "50%"] : ["50%", "45%"], avoidLabelOverlap: true, label: { show: false }, itemStyle: { borderColor: cssVar("--surface"), borderWidth: 2, borderRadius: 4 },
      emphasis: { scale: true, scaleSize: 4 }, data: items.map((i) => ({ name: i[labelKey], value: Math.round(i[valueKey] * 100) / 100 })) }] });
}
export function disposeCharts() { state.charts.forEach((c) => { try { c.dispose(); } catch (e) {} }); state.charts = []; }
window.addEventListener("resize", () => state.charts.forEach((c) => c.resize()));

// ---------- Markdown seguro (se escapa todo primero)
export function md(src) {
  const lines = esc(src || "").split("\n"); const out = []; let list = false, table = [];
  const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*(?!\s)(.+?)\*/g, "$1<i>$2</i>").replace(/_(.+?)_/g, "<i>$1</i>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
  const flushTable = () => { if (!table.length) return; const rows = table.filter((r) => !/^\|[\s\-:|]+\|$/.test(r));
    out.push("<table>" + rows.map((r, i) => "<tr>" + r.split("|").slice(1, -1).map((c) => `<${i ? "td" : "th"}>${inline(c.trim())}</${i ? "td" : "th"}>`).join("") + "</tr>").join("") + "</table>"); table = []; };
  for (const l of lines) {
    if (/^\|.*\|$/.test(l.trim())) { table.push(l.trim()); continue; } else flushTable();
    const m = l.match(/^\s*[-*•]\s+(.*)/) || l.match(/^\s*\d+[.)]\s+(.*)/);
    if (m) { if (!list) { out.push("<ul>"); list = true; } out.push(`<li>${inline(m[1])}</li>`); continue; }
    if (list) { out.push("</ul>"); list = false; }
    const h = l.match(/^(#{1,4})\s+(.*)/);
    if (h) out.push(`<h${Math.min(h[1].length + 1, 4)}>${inline(h[2])}</h${Math.min(h[1].length + 1, 4)}>`);
    else if (l.trim() === "---") out.push('<div class="sep"></div>');
    else if (/^&gt;\s?/.test(l.trim())) out.push(`<blockquote>${inline(l.trim().replace(/^&gt;\s?/, ""))}</blockquote>`);
    else if (l.trim()) out.push(`<p>${inline(l)}</p>`);
  }
  flushTable(); if (list) out.push("</ul>");
  return out.join("");
}

export function emptyState(title, text, action = "") { return `<div class="empty"><b>${esc(title)}</b>${esc(text)}${action ? `<div style="margin-top:12px">${action}</div>` : ""}</div>`; }
