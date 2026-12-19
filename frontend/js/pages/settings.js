import { api, esc, eur, pct, dt, busy, toast, modal, emptyState } from "../core.js";

export default async function (view, _arg, alive) {
  const s = await api("/settings");
  if (!alive()) return;
  const L = s.llm, F = s.fee_model;
  view.innerHTML = `<div class="page-head"><div><h1>Ajustes y seguridad</h1><div class="sub">Aplicación privada en localhost (127.0.0.1). Datos y credenciales solo en este equipo.${s.demo ? " · MODO DEMOSTRACIÓN" : ""}</div></div></div>
  <div class="grid g2">
    <div class="card"><div class="card-head"><h2>Controles de seguridad</h2></div>
      <div class="stack">
        <label class="row"><span class="switch"><input type="checkbox" id="ro" ${s.read_only ? "checked" : ""}><span></span></span><div><b>Modo solo lectura</b><div class="xs muted">Impide preparar y aprobar órdenes. Consulta y análisis siguen activos. Para desactivarlo se pide la contraseña.</div></div></label>
        <div class="row"><span class="badge ${s.kill_switch ? "red" : "green"}">${s.kill_switch ? "PARADA ACTIVA" : "Sistema operativo"}</span><span class="xs muted">El botón «Parada» de la barra superior detiene órdenes, IA y automatizaciones.</span></div>
        <div class="sep"></div><h4>Cambiar contraseña</h4>
        <div class="form-grid" style="grid-template-columns:1fr 1fr"><label class="f">Actual<input type="password" id="pw0" autocomplete="current-password"></label><label class="f">Nueva (≥12, letras y números)<input type="password" id="pw1" autocomplete="new-password"></label></div>
        <div><button class="btn" id="pw">Cambiar contraseña</button></div>
        <div class="xs muted">Sesiones de 12 h, cookie HttpOnly/SameSite=Strict, protección CSRF y bloqueo tras 5 intentos fallidos. El servidor rechaza peticiones con un Host distinto de localhost.</div></div></div>
    <div class="card"><div class="card-head"><h2>Inteligencia artificial</h2></div>
      <div class="form-grid" style="grid-template-columns:1fr 1fr">
        <label class="f">Proveedor del asistente<select id="l-p"><option value="claude_cli" ${L.provider === "claude_cli" ? "selected" : ""}>Claude Code (tu sesión)</option><option value="off" ${L.provider === "off" ? "selected" : ""}>Desactivado</option></select></label>
        <label class="f">Modelo de Claude (opcional)<input id="l-m" value="${esc(L.claude_model)}" placeholder="Por defecto de tu plan"></label>
        <label class="f">Tiempo máximo (s)<input type="number" id="l-t" min="10" max="1800" value="${esc(L.timeout_s)}"></label></div>
      <label class="row" style="margin-top:10px"><span class="switch"><input type="checkbox" id="l-s" ${L.claude_skills ? "checked" : ""}><span></span></span><div><b>Permitir a Claude usar las skills instaladas</b><div class="xs muted">Solo herramientas de lectura (Read, Grep, Glob, Skill): sin terminal, escritura ni red. Puede leer ficheros de este equipo, no solo los del proyecto, así que actívalo únicamente si te fías de las fuentes de noticias configuradas. Respuestas más lentas y mayor consumo.</div></div></label>
      <div class="row" style="margin-top:12px"><button class="btn primary" id="l-save">Guardar</button></div>
      <div class="xs muted" style="margin-top:8px">No se compra acceso a la API: se usa el comando <code>claude</code> de Claude Code con tu inicio de sesión actual. Claude Code es la única IA de la plataforma; si no está disponible, solo se ofrecen cálculos locales sin IA.</div></div>
    <div class="card"><div class="card-head"><h2>Comisiones del bróker (estimación)</h2></div>
      <div class="form-grid" style="grid-template-columns:1fr 1fr"><label class="f">Fija por orden (€)<input type="number" step="0.01" id="f-fx" value="${F.fixed_eur}"></label>
        <label class="f">Variable (%)<input type="number" step="0.01" id="f-p" value="${F.pct * 100}"></label><label class="f">Cambio de divisa (%)<input type="number" step="0.01" id="f-c" value="${F.fx_pct * 100}"></label>
        <label class="f">Mínimo (€)<input type="number" step="0.01" id="f-m" value="${F.min_eur}"></label></div>
      <div class="row" style="margin-top:12px"><button class="btn primary" id="f-save">Guardar</button><span class="xs muted">Introduce las tarifas reales de tu bróker.</span></div></div>
    <div class="card"><div class="card-head"><h2>Fuentes de datos</h2></div>
      <label class="f">Contacto para SEC EDGAR (User-Agent)<input id="sec" value="${esc(s.sec_contact)}" placeholder="Nombre correo@ejemplo.com"><span class="help">La SEC exige identificarse con nombre y correo para usar su API gratuita. Se envía solo a sec.gov.</span></label>
      <div class="row" style="margin-top:10px"><button class="btn" id="sec-save">Guardar contacto</button></div>
      <div class="sep"></div><h4>Fuentes de noticias (RSS)</h4><div id="feeds" class="stack" style="margin-top:8px"></div>
      <div class="row" style="margin-top:10px"><button class="btn sm" id="feed-add">Añadir fuente</button><button class="btn sm primary" id="feed-save">Guardar fuentes</button></div>
      <div class="xs muted" style="margin-top:6px">Además se consultan automáticamente Yahoo Finance y SEC EDGAR por cada empresa en cartera o en investigación. El texto externo se sanea y se trata como dato no fiable.</div></div>
    <div class="card"><div class="card-head"><h2>Diagnóstico del sistema</h2><div class="right"><button class="btn sm" id="d-loc">Comprobar</button><button class="btn sm primary" id="d-net">Comprobar con fuentes de Internet</button></div></div><div id="diag">${emptyState("Pulsa «Comprobar»", "")}</div></div>
    <div class="card"><div class="card-head"><h2>Copias de seguridad y datos</h2><div class="right"><button class="btn sm primary" id="b-new">Crear copia ahora</button></div></div>
      <div id="backups"></div><div class="sep"></div>
      <div class="row"><a class="btn sm" href="/api/export" download>Exportar todos mis datos (JSON)</a><button class="btn sm" id="audit">Ver registro de auditoría</button></div>
      <div class="xs muted" style="margin-top:8px">Las copias se guardan en la carpeta backups del proyecto (se conservan las 30 últimas). Para restaurar, usa scripts\\windows\\restaurar.ps1 con la aplicación parada.</div></div>
  </div>`;
  const reload = () => window.dispatchEvent(new HashChangeEvent("hashchange"));
  view.querySelector("#ro").onchange = async (e) => {
    const box = e.target;
    if (box.checked) { await api("/safety", { method: "POST", body: { read_only: true } }); toast("Modo solo lectura activado"); return; }
    box.checked = true;  // sigue activo hasta confirmar con la contraseña
    modal({ title: "Desactivar el modo solo lectura", body: `<label class="f">Contraseña del titular<input type="password" id="ro-pw" autocomplete="current-password"></label>`,
      foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="ro-off">Desactivar</button>`,
      onMount: (m, close) => m.querySelector("#ro-off").onclick = async () => { try { await api("/safety", { method: "POST", body: { read_only: false, password: m.querySelector("#ro-pw").value } }); box.checked = false; close(); toast("Modo solo lectura desactivado"); } catch (err) { toast(err.message, true); } } });
  };
  view.querySelector("#pw").onclick = (e) => busy(e.currentTarget, async () => { await api("/auth/password", { method: "POST", body: { old: view.querySelector("#pw0").value, new: view.querySelector("#pw1").value } });
    toast("Contraseña cambiada. Vuelve a iniciar sesión."); location.hash = "#/login"; location.reload(); });
  view.querySelector("#l-save").onclick = (e) => busy(e.currentTarget, async () => { const g = (x) => view.querySelector(x);
    await api("/settings", { method: "PUT", body: { llm: { provider: g("#l-p").value, claude_model: g("#l-m").value.trim(), timeout_s: +g("#l-t").value || 240, claude_skills: g("#l-s").checked } } }); toast("Ajustes de IA guardados"); });
  view.querySelector("#f-save").onclick = (e) => busy(e.currentTarget, async () => { const g = (x) => +view.querySelector(x).value || 0;
    await api("/settings", { method: "PUT", body: { fee_model: { fixed_eur: g("#f-fx"), pct: g("#f-p") / 100, fx_pct: g("#f-c") / 100, min_eur: g("#f-m") } } }); toast("Comisiones guardadas"); });
  view.querySelector("#sec-save").onclick = (e) => busy(e.currentTarget, async () => { await api("/settings", { method: "PUT", body: { sec_contact: view.querySelector("#sec").value.trim() } }); toast("Contacto SEC guardado"); });
  let feeds = s.news_feeds.map((f) => ({ ...f }));
  const drawFeeds = () => { view.querySelector("#feeds").innerHTML = feeds.map((f, i) => `<div class="row" style="flex-wrap:nowrap"><span class="switch"><input type="checkbox" data-fe="${i}" ${f.enabled !== false ? "checked" : ""}><span></span></span>
    <input data-fn="${i}" value="${esc(f.name)}" style="flex:1"><select data-fc="${i}" style="width:150px">${["mercados", "economia", "tecnologia", "ia", "oficial"].map((c) => `<option ${f.category === c ? "selected" : ""}>${c}</option>`).join("")}</select>
    <input data-fu="${i}" value="${esc(f.url)}" style="flex:2"><button class="btn ghost sm" data-fd="${i}">✕</button></div>`).join("");
    view.querySelectorAll("[data-fd]").forEach((b) => b.onclick = () => { feeds.splice(+b.dataset.fd, 1); drawFeeds(); });
    view.querySelectorAll("[data-fe],[data-fn],[data-fc],[data-fu]").forEach((x) => x.onchange = () => { const i = +(x.dataset.fe ?? x.dataset.fn ?? x.dataset.fc ?? x.dataset.fu);
      if (x.dataset.fe != null) feeds[i].enabled = x.checked; if (x.dataset.fn != null) feeds[i].name = x.value; if (x.dataset.fc != null) feeds[i].category = x.value; if (x.dataset.fu != null) feeds[i].url = x.value; }); };
  drawFeeds();
  view.querySelector("#feed-add").onclick = () => { feeds.push({ name: "Nueva fuente", url: "https://", category: "mercados" }); drawFeeds(); };
  view.querySelector("#feed-save").onclick = (e) => busy(e.currentTarget, async () => { await api("/settings", { method: "PUT", body: { news_feeds: feeds } }); toast("Fuentes guardadas"); });
  const diag = async (net, btn) => busy(btn, async () => { const r = await api("/system/diagnostics", { method: net ? "POST" : "GET" });
    const groups = [...new Set(r.checks.map((c) => c.group))];
    view.querySelector("#diag").innerHTML = groups.map((g) => `<h4 style="margin-top:8px">${esc(g)}</h4><div class="table-wrap"><table class="t"><tbody>${r.checks.filter((c) => c.group === g).map((c) =>
      `<tr><td>${esc(c.name)}</td><td><span class="badge ${c.ok ? "green" : "amber"}">${c.ok ? "OK" : "Revisar"}</span></td><td class="xs muted" style="white-space:normal">${esc(c.detail)}</td></tr>`).join("")}</tbody></table></div>`).join(""); });
  view.querySelector("#d-loc").onclick = (e) => diag(false, e.currentTarget);
  view.querySelector("#d-net").onclick = (e) => diag(true, e.currentTarget);
  const drawB = async () => { const b = await api("/system/backups"); view.querySelector("#backups").innerHTML = b.length ? `<div class="table-wrap" style="max-height:200px;overflow:auto"><table class="t"><tbody>${b.slice(0, 15).map((x) =>
    `<tr><td class="mono xs">${esc(x.file)}</td><td class="num xs">${(x.size / 1024).toFixed(0)} KB</td><td class="xs muted">${dt(x.modified, true)}</td></tr>`).join("")}</tbody></table></div>` : emptyState("Sin copias", ""); };
  drawB();
  view.querySelector("#b-new").onclick = (e) => busy(e.currentTarget, async () => { await api("/system/backup", { method: "POST" }); toast("Copia creada"); drawB(); });
  view.querySelector("#audit").onclick = async () => { const a = await api("/audit?limit=300");
    modal({ title: "Registro de auditoría", wide: true, body: `<div class="notice ${a.chain.ok ? "green" : "red"} small" style="margin-bottom:10px">Cadena de hashes ${a.chain.ok ? "íntegra" : "ROTA en la entrada " + a.chain.broken_at} · ${a.chain.entries} entradas</div>
      <div class="table-wrap" style="max-height:60vh;overflow:auto"><table class="t"><tbody>${a.entries.map((x) => `<tr><td class="xs">${dt(x.ts, true)}</td><td class="xs">${esc(x.actor)}</td><td class="xs"><b>${esc(x.action)}</b></td>
      <td class="xs muted" style="white-space:normal;max-width:420px">${esc((x.detail || "").slice(0, 240))}</td></tr>`).join("")}</tbody></table></div>` }); };
}
