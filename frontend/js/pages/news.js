import { api, esc, dt, emptyState, busy, toast } from "../core.js";

export default async function (view, _arg, alive) {
  let cat = "", q = "";
  const load = async () => {
    const d = await api(`/news?${cat ? "category=" + cat + "&" : ""}${q ? "q=" + encodeURIComponent(q) : ""}`);
    if (!alive()) return;
    view.querySelector("#tabs").innerHTML = `<button data-c="" class="${!cat ? "on" : ""}">Todas</button>` + Object.entries(d.categories).map(([k, l]) =>
      `<button data-c="${k}" class="${cat === k ? "on" : ""}">${esc(l)} <span class="muted xs">${d.counts[k] || 0}</span></button>`).join("");
    view.querySelectorAll("#tabs button").forEach((b) => b.onclick = () => { cat = b.dataset.c; load(); });
    view.querySelector("#flag").textContent = d.flagged ? `${d.flagged} elementos con texto sospechoso de contener instrucciones se han aislado y no se muestran.` : "";
    view.querySelector("#list").innerHTML = d.items.length ? d.items.map((n) => `<div class="list-item">
      <div style="flex:1;min-width:0"><a class="news-title" href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>
        ${n.summary ? `<div class="small muted" style="margin-top:4px">${esc(n.summary.slice(0, 320))}${n.summary.length > 320 ? "…" : ""}</div>` : ""}
        <div class="meta"><b>${esc(n.source || n.feed || "")}</b> · ${dt(n.published || n.fetched_at, true)}
          ${n.categories.map((c) => `<span class="badge">${esc(d.categories[c] || c)}</span>`).join("")}
          ${n.tickers.length ? "Empresas: " + n.tickers.map((t) => `<a class="badge green" href="#/activo/${encodeURIComponent(t)}">${esc(t)}</a>`).join("") : ""}</div>
        <div class="meta"><span class="badge ${n.impact === "posible positivo" ? "green" : n.impact === "posible negativo" ? "red" : ""}">Impacto: ${esc(n.impact)}</span>
          <span class="xs">${esc(n.impact_note || "")}</span> <a class="link xs" href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">Enlace original ↗</a></div></div></div>`).join("")
      : emptyState("Sin noticias", "Pulsa «Actualizar noticias». Requiere conexión a Internet.");
  };
  view.innerHTML = `<div class="page-head"><div><h1>Centro de noticias</h1><div class="sub">Fuentes oficiales (Fed, BCE, SEC), prensa económica y feeds por empresa. Titulares externos: datos no verificados.</div></div>
    <div class="actions"><input id="q" placeholder="Buscar…" style="width:200px"><button class="btn primary" id="refresh">Actualizar noticias</button></div></div>
    <div class="card" style="margin-bottom:14px"><div class="card-head"><h2>Indicadores macroeconómicos</h2><div class="right"><button class="btn sm" id="macro-run">Actualizar (FRED, BCE)</button></div></div><div class="grid g4" id="macro"></div></div>
    <div class="tabs" id="tabs" style="margin-bottom:14px"></div>
    <div class="notice small" style="margin-bottom:14px">El «posible impacto» es una estimación automática por palabras clave sobre titular y resumen. <b>No es un hecho confirmado</b> ni una recomendación. Contrasta siempre en la fuente original. <span id="flag"></span></div>
    <div class="card"><div class="list" id="list"><div class="loader">Cargando…</div></div></div>`;
  const m = await api("/macro");
  view.querySelector("#macro").innerHTML = m.latest.map((x) => `<div class="kpi"><div class="label">${esc(x.name)}</div><div class="value" style="font-size:20px">${x.value == null ? "n/d" : x.value.toLocaleString("es-ES", { maximumFractionDigits: 2 }) + " " + esc(x.unit)}</div>
    <div class="hint">${x.date ? esc(x.date) + " · " + esc(x.source) : "Sin datos: pulsa Actualizar"}${x.prev != null && x.value != null ? ` · anterior ${x.prev.toLocaleString("es-ES", { maximumFractionDigits: 2 })}` : ""}</div></div>`).join("");
  view.querySelector("#macro-run").onclick = (e) => busy(e.currentTarget, async () => { const r = await api("/agents/macro/run", { method: "POST" });
    const errs = Object.entries(r).filter(([, v]) => typeof v === "string"); toast(errs.length ? `Macro con ${errs.length} series sin datos` : "Indicadores actualizados", errs.length > 0); window.dispatchEvent(new HashChangeEvent("hashchange")); });
  let t; view.querySelector("#q").oninput = (e) => { clearTimeout(t); t = setTimeout(() => { q = e.target.value; load(); }, 300); };
  view.querySelector("#refresh").onclick = (e) => busy(e.currentTarget, async () => {
    const r = await api("/agents/noticias/run", { method: "POST" });
    const bad = r.feeds.filter((f) => !f.ok);
    toast(`${r.new} noticias nuevas${bad.length ? ` · ${bad.length} fuentes sin respuesta: ${bad.map((f) => f.name).join(", ")}` : ""}`, bad.length === r.feeds.length);
    load(); });
  await load();
}
