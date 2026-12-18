import { api, esc, dt, busy, toast, ago, emptyState } from "../core.js";

export default async function (view, _arg, alive) {
  const d = await api("/agents");
  if (!alive()) return;
  view.innerHTML = `<div class="page-head"><div><h1>Equipo y automatización</h1><div class="sub">Agentes especializados coordinados por el Director de inversiones. Las tareas solo se ejecutan mientras la aplicación está en marcha en tu ordenador (no 24/7).</div></div>
    <div class="actions"><label class="row small"><span class="switch"><input type="checkbox" id="auto" ${d.automation ? "checked" : ""}><span></span></span>Automatización activa</label></div></div>
  <div class="grid g3">${d.agents.map((a) => `<div class="card"><div class="card-head"><h3>${esc(a.name)}</h3><div class="right"><button class="btn sm" data-run="${a.key}">Ejecutar</button></div></div>
    <p class="small muted" style="margin:0 0 8px">${esc(a.description)}</p>
    <div class="xs muted">Último resultado: ${a.last ? `${dt(a.last.created_at, true)} · ${esc(a.last.kind)} · incertidumbre ${esc(a.last.uncertainty || "—")}` : "nunca"}</div>
    <button class="btn ghost sm" data-out="${a.key}" style="margin-top:6px">Ver resultados</button></div>`).join("")}</div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Tareas programadas</h2><div class="right"><span class="small muted">Frecuencias en minutos; mínimos para respetar los límites de las fuentes gratuitas</span></div></div>
    <div class="table-wrap"><table class="t"><thead><tr><th>Tarea</th><th>Activa</th><th>Frecuencia (min)</th><th>Última ejecución</th><th>Estado</th><th></th></tr></thead><tbody>
    ${d.jobs.map((j) => `<tr><td><b>${esc(j.label)}</b><div class="xs muted">${esc(j.name)}</div></td>
      <td><label class="switch"><input type="checkbox" data-en="${j.name}" ${j.enabled ? "checked" : ""}><span></span></label></td>
      <td><input type="number" min="5" value="${j.interval_min}" data-iv="${j.name}" style="width:100px"></td>
      <td class="small">${j.last_run ? `${dt(j.last_run, true)}<div class="xs muted">${esc(ago(j.last_run))}</div>` : "nunca"}</td>
      <td style="white-space:normal;max-width:360px"><span class="badge ${j.last_status === "ok" ? "green" : j.last_status === "error" ? "red" : ""}">${esc(j.running ? "en curso" : j.last_status || "—")}</span>
        <div class="xs muted">${esc((j.last_message || "").slice(0, 160))}</div></td>
      <td><button class="btn sm" data-job="${j.name}">Ejecutar ahora</button></td></tr>`).join("")}</tbody></table></div></div>
  <div class="card" style="margin-top:16px" id="out-card" hidden><div class="card-head"><h2 id="out-t"></h2></div><div id="out"></div></div>`;
  const reload = () => window.dispatchEvent(new HashChangeEvent("hashchange"));
  view.querySelector("#auto").onchange = async (e) => { await api("/settings", { method: "PUT", body: { automation: e.target.checked } }); toast(e.target.checked ? "Automatización activada (se aplica al reiniciar si estaba parada)" : "Automatización desactivada"); };
  view.querySelectorAll("[data-run]").forEach((b) => b.onclick = (e) => busy(e.currentTarget, async () => {
    toast(b.dataset.run === "director" ? "Ciclo completo en marcha (puede tardar varios minutos)…" : "Ejecutando…");
    const r = await api(`/agents/${b.dataset.run}/run`, { method: "POST" }); showOut(b.dataset.run, r); }));
  view.querySelectorAll("[data-out]").forEach((b) => b.onclick = async () => { const r = await api("/research?agent=" + b.dataset.out); showOut(b.dataset.out, r); });
  view.querySelectorAll("[data-job]").forEach((b) => b.onclick = (e) => busy(e.currentTarget, async () => { const r = await api(`/jobs/${b.dataset.job}/run`, { method: "POST" }); toast(`${b.dataset.job}: ${r.status}`, r.status === "error"); reload(); }));
  view.querySelectorAll("[data-en]").forEach((c) => c.onchange = async () => { await api("/jobs/" + c.dataset.en, { method: "PUT", body: { enabled: c.checked } }); toast("Guardado"); });
  view.querySelectorAll("[data-iv]").forEach((c) => c.onchange = async () => { const r = await api("/jobs/" + c.dataset.iv, { method: "PUT", body: { interval_min: +c.value } });
    c.value = r.find((j) => j.name === c.dataset.iv).interval_min; toast("Frecuencia guardada"); });
  function showOut(key, r) {
    view.querySelector("#out-card").hidden = false;
    view.querySelector("#out-t").textContent = "Resultado · " + (d.agents.find((a) => a.key === key) || {}).name;
    view.querySelector("#out").innerHTML = Array.isArray(r) && r.length && r[0].agent ? r.slice(0, 10).map((x) => `<div class="list-item"><div style="min-width:0;flex:1"><div class="meta">${dt(x.created_at, true)} · ${esc(x.kind)}${x.ticker ? " · " + esc(x.ticker) : ""} · fuentes: ${esc(JSON.parse(x.sources || "[]").join(", ") || "—")} · incertidumbre: ${esc(x.uncertainty || "—")}</div>
      <pre class="xs" style="white-space:pre-wrap;max-height:260px;overflow:auto">${esc(pretty(x.content))}</pre></div></div>`).join("")
      : `<pre class="xs" style="white-space:pre-wrap;max-height:420px;overflow:auto">${esc(JSON.stringify(r, null, 2))}</pre>` || emptyState("Sin resultados", "");
    view.querySelector("#out-card").scrollIntoView({ behavior: "smooth" });
  }
}
function pretty(s) { try { return JSON.stringify(JSON.parse(s), null, 2); } catch (e) { return s; } }
