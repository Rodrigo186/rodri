import { api, esc, dt, busy, toast, ago, emptyState, md } from "../core.js";

// Cada departamento: agente automático de la plataforma + especialista de Claude Code (.claude/agents)
const DEPTS = [
  ["investigacion", "investigacion", "Investigación de oportunidades"],
  [null, "tecnico", "Análisis técnico (corto plazo)"],
  [null, "etf-fondos", "ETF y fondos indexados"],
  [null, "mercado-europeo", "Bolsa española y europea"],
  [null, "dividendos", "Dividendos y rentas"],
  [null, "tendencias", "Tendencias y temas"],
  [null, "catalizadores", "Catalizadores y resultados"],
  ["financiero", "financiero", "Análisis financiero"],
  ["noticias", "noticias", "Noticias"],
  ["macro", "macro", "Macroeconomía y tendencias"],
  ["carteras", "carteras", "Carteras y simulación"],
  [null, "seguimiento", "Seguimiento de posiciones"],
  ["riesgos", "riesgos", "Riesgos"],
  [null, "fiscal", "Fiscalidad (IRPF)"],
  [null, "disciplina", "Disciplina y sesgos"],
  ["operativo", "operaciones", "Operaciones y datos"],
  ["auditor", "auditor", "Auditoría"],
  [null, "scenario-analyst", "Escenarios"],
  [null, "strategy-reviewer", "Segunda opinión"],
];

export default async function (view, _arg, alive) {
  const d = await api("/agents");
  if (!alive()) return;
  const A = Object.fromEntries(d.agents.map((a) => [a.key, a]));
  const C = Object.fromEntries(d.claude_agents.map((a) => [a.name, a]));
  const J = Object.fromEntries(d.jobs.map((j) => [j.name, j]));
  const cj = J.comite || {};
  const cm = d.committee;
  view.innerHTML = `<div class="page-head"><div><h1>Equipo y automatización</h1><div class="sub">Tu equipo de inversión: un Director, ocho agentes automáticos y ${d.claude_agents.length} especialistas de Claude Code, que se activan solos según lo que pidas. Trabajan mientras la aplicación está abierta en tu ordenador (no 24/7). Proponen; tú decides.</div></div>
    <div class="actions"><label class="row small"><span class="switch"><input type="checkbox" id="auto" ${d.automation ? "checked" : ""}><span></span></span>Automatización activa</label></div></div>

  <div class="card committee"><div class="card-head"><h2>Comité de inversión diario</h2>
    <div class="right" style="flex-wrap:wrap;gap:8px"><span class="badge ${d.claude.available ? "green" : "amber"}">${d.claude.available ? "Claude Code disponible" : "Claude Code no encontrado"}</span>
      <button class="btn primary sm" id="cm-run">Reunir al comité ahora</button></div></div>
    <p class="small muted" style="margin:0 0 10px">El Director (Claude Code) reúne lo que preparan los agentes (mercado, cartera, riesgos, noticias, macro y cribado por horizonte) y redacta un acta con oportunidades y <b>propuestas</b>. Nunca ejecuta operaciones ni mueve dinero.
      Programado: ${cj.enabled ? `cada ${Math.round((cj.interval_min || 1440) / 60)} h` : "desactivado"} · última reunión: ${cm ? `${dt(cm.created_at, true)} (${esc(ago(cm.created_at))})` : "nunca"}${cj.enabled && cj.last_run ? ` · próxima automática hacia ${dt(new Date(new Date(cj.last_run).getTime() + (cj.interval_min || 1440) * 60000).toISOString(), true)}` : ""}. Cada reunión consume de tu cuota de Claude Code.</p>
    <div id="cm-body">${cm ? `<div class="xs muted" style="margin-bottom:8px">Acta del ${dt(cm.created_at, true)} · fuentes: ${esc(JSON.parse(cm.sources || "[]").join(", "))} · incertidumbre ${esc(cm.uncertainty || "—")}</div><div class="md acta">${md(cm.content)}</div>`
      : emptyState("Todavía no se ha reunido", "Pulsa «Reunir al comité ahora» (tarda alrededor de un minuto).")}</div></div>

  <h2 style="margin:22px 0 10px">Organigrama</h2>
  <div class="org-top card"><div><div class="xs muted">DIRECCIÓN</div><b>${esc(A.director.name)}</b><div class="small muted">${esc(A.director.description)} Con Claude Code: preside el comité y delega en los especialistas.</div>
    <div class="xs muted" style="margin-top:4px">Último ciclo: ${A.director.last ? dt(A.director.last.created_at, true) : "nunca"}</div></div>
    <div class="row" style="gap:6px"><button class="btn sm" data-run="director">Ciclo completo</button><button class="btn ghost sm" data-out="director">Ver resultados</button></div></div>
  <div class="org-grid">${DEPTS.map(([k, ck, title]) => { const a = k && A[k], c = C[ck]; return `<div class="card org-card">
    <div class="xs muted">${esc(title.toUpperCase())}</div>
    ${a ? `<div class="org-row"><span class="badge">Automático</span><div><b>${esc(a.name)}</b><div class="small muted">${esc(a.description)}</div>
      <div class="xs muted">Último resultado: ${a.last ? `${dt(a.last.created_at, true)} · ${esc(a.last.kind)}` : "nunca"}</div>
      <div class="row" style="gap:6px;margin-top:6px"><button class="btn sm" data-run="${a.key}">Ejecutar</button><button class="btn ghost sm" data-out="${a.key}">Ver resultados</button></div></div></div>` : ""}
    ${c ? `<div class="org-row"><span class="badge green">Claude Code</span><div><b>Especialista «${esc(c.name)}»</b><div class="small muted">${esc(c.description)}</div>
      <div class="xs muted">Se activa cuando hablas con Claude Code (o en el comité). Herramientas: ${esc(c.tools || "—")}</div></div></div>` : ""}
  </div>`; }).join("")}</div>

  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Tareas programadas</h2><div class="right"><span class="small muted">Frecuencias en minutos; mínimos para respetar los límites de las fuentes gratuitas</span></div></div>
    <div class="table-wrap"><table class="t"><thead><tr><th>Tarea</th><th>Activa</th><th>Frecuencia (min)</th><th>Última ejecución</th><th>Estado</th><th></th></tr></thead><tbody>
    ${d.jobs.map((j) => `<tr><td><b>${esc(j.label)}</b><div class="xs muted">${esc(j.name)}</div></td>
      <td><label class="switch"><input type="checkbox" data-en="${j.name}" ${j.enabled ? "checked" : ""}><span></span></label></td>
      <td><input type="number" min="5" value="${j.interval_min}" data-iv="${j.name}" style="width:100px"></td>
      <td class="small">${j.last_run ? `${dt(j.last_run, true)}<div class="xs muted">${esc(ago(j.last_run))}</div>` : "nunca"}</td>
      <td style="white-space:normal;max-width:360px"><span class="badge ${j.last_status === "ok" ? "green" : j.last_status === "error" ? "red" : ""}">${esc(j.running ? "en curso" : j.last_status || "—")}</span>
        <div class="xs muted">${esc((j.last_message || "").slice(0, 160))}</div></td>
      <td><button class="btn sm" data-job="${j.name}">Ejecutar ahora</button></td></tr>`).join("")}</tbody></table></div></div>

  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Skills del equipo (${d.skills.length})</h2><div class="right"><span class="small muted">Metodologías que usa Claude Code; pasa el ratón para ver qué hace cada una</span></div></div>
    <div class="chips">${d.skills.map((s) => `<span class="chip" title="${esc(s.description)}">${esc(s.name)}</span>`).join("")}</div></div>
  <div class="card" style="margin-top:16px" id="out-card" hidden><div class="card-head"><h2 id="out-t"></h2></div><div id="out"></div></div>`;

  const reload = () => window.dispatchEvent(new HashChangeEvent("hashchange"));
  view.querySelector("#auto").onchange = async (e) => { await api("/settings", { method: "PUT", body: { automation: e.target.checked } }); toast(e.target.checked ? "Automatización activada (se aplica al reiniciar si estaba parada)" : "Automatización desactivada"); };
  view.querySelector("#cm-run").onclick = (e) => busy(e.currentTarget, async () => {
    toast("El comité se está reuniendo (alrededor de un minuto)…");
    const r = await api("/agents/comite/run", { method: "POST" });
    toast(r.ai ? "Acta lista (Claude Code)" : "Acta generada sin IA: " + (r.status || ""), !r.ai); reload(); }).catch(() => {});
  view.querySelectorAll("[data-run]").forEach((b) => b.onclick = (e) => busy(e.currentTarget, async () => {
    toast(b.dataset.run === "director" ? "Ciclo completo en marcha (puede tardar varios minutos)…" : "Ejecutando…");
    const r = await api(`/agents/${b.dataset.run}/run`, { method: "POST" }); showOut(b.dataset.run, r); }).catch(() => {}));
  view.querySelectorAll("[data-out]").forEach((b) => b.onclick = async () => { const r = await api("/research?agent=" + b.dataset.out); showOut(b.dataset.out, r); });
  view.querySelectorAll("[data-job]").forEach((b) => b.onclick = (e) => busy(e.currentTarget, async () => { const r = await api(`/jobs/${b.dataset.job}/run`, { method: "POST" }); toast(`${b.dataset.job}: ${r.status}`, r.status === "error"); reload(); }).catch(() => {}));
  view.querySelectorAll("[data-en]").forEach((c) => c.onchange = async () => { await api("/jobs/" + c.dataset.en, { method: "PUT", body: { enabled: c.checked } }); toast("Guardado"); });
  view.querySelectorAll("[data-iv]").forEach((c) => c.onchange = async () => { const r = await api("/jobs/" + c.dataset.iv, { method: "PUT", body: { interval_min: +c.value } });
    c.value = r.find((j) => j.name === c.dataset.iv).interval_min; toast("Frecuencia guardada"); });
  function showOut(key, r) {
    view.querySelector("#out-card").hidden = false;
    view.querySelector("#out-t").textContent = "Resultado · " + (A[key] || {}).name;
    view.querySelector("#out").innerHTML = Array.isArray(r) && r.length && r[0].agent ? r.slice(0, 10).map((x) => `<div class="list-item"><div style="min-width:0;flex:1"><div class="meta">${dt(x.created_at, true)} · ${esc(x.kind)}${x.ticker ? " · " + esc(x.ticker) : ""} · fuentes: ${esc(JSON.parse(x.sources || "[]").join(", ") || "—")} · incertidumbre: ${esc(x.uncertainty || "—")}</div>
      ${x.kind === "comite" ? `<div class="md">${md(x.content)}</div>` : `<pre class="xs" style="white-space:pre-wrap;max-height:260px;overflow:auto">${esc(pretty(x.content))}</pre>`}</div></div>`).join("")
      : Array.isArray(r) && !r.length ? emptyState("Sin resultados", "Este agente todavía no ha guardado resultados.")
      : `<pre class="xs" style="white-space:pre-wrap;max-height:420px;overflow:auto">${esc(JSON.stringify(r, null, 2))}</pre>`;
    view.querySelector("#out-card").scrollIntoView({ behavior: "smooth" });
  }
}
function pretty(s) { try { return JSON.stringify(JSON.parse(s), null, 2); } catch (e) { return s; } }
