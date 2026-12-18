import { api, esc, md, dt, busy, toast, emptyState } from "../core.js";

export default async function (view, _arg, alive) {
  const list = await api("/reports");
  if (!alive()) return;
  view.innerHTML = `<div class="page-head"><div><h1>Informes</h1><div class="sub">Diarios, semanales y mensuales. Se generan automáticamente mientras la aplicación está en marcha y se guardan también en data/reports.</div></div>
    <div class="actions"><button class="btn" data-k="diario">Generar diario</button><button class="btn" data-k="semanal">Generar semanal</button><button class="btn primary" data-k="mensual">Generar mensual</button></div></div>
  <div class="grid" style="grid-template-columns:280px minmax(0,1fr)" id="g"><div class="card"><div class="list" id="list">${list.length ? list.map((r) =>
    `<a class="list-item" href="#" data-id="${r.id}"><div><b class="small">${esc(r.title)}</b><div class="meta">${esc(r.kind)} · ${dt(r.created_at, true)}</div></div></a>`).join("") : emptyState("Sin informes", "Genera el primero.")}</div></div>
    <div class="card md" id="rep">${emptyState("Selecciona un informe", "")}</div></div>`;
  if (innerWidth < 900) view.querySelector("#g").style.gridTemplateColumns = "1fr";
  const open = async (id) => { const r = await api("/reports/" + id); view.querySelector("#rep").innerHTML = `<div class="row" style="justify-content:flex-end"><button class="btn sm" id="dl">Descargar .md</button></div>` + md(r.content);
    view.querySelector("#dl").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([r.content], { type: "text/markdown" })); a.download = r.title.replace(/\s+/g, "-") + ".md"; a.click(); }; };
  view.querySelectorAll("[data-id]").forEach((a) => a.onclick = (e) => { e.preventDefault(); open(a.dataset.id); });
  if (list.length) open(list[0].id);
  view.querySelectorAll("[data-k]").forEach((b) => b.onclick = (e) => busy(e.currentTarget, async () => { await api("/reports", { method: "POST", body: { kind: b.dataset.k } }); toast("Informe generado"); window.dispatchEvent(new HashChangeEvent("hashchange")); }));
}
