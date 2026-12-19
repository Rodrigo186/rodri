import { api, state, esc, icon, toast, disposeCharts, ago, modal, busy } from "./core.js";
import dashboard from "./pages/dashboard.js";
import portfolio from "./pages/portfolio.js";
import asset from "./pages/asset.js";
import newsPage from "./pages/news.js";
import opportunities from "./pages/opportunities.js";
import simulator from "./pages/simulator.js";
import strategy from "./pages/strategy.js";
import operations from "./pages/operations.js";
import riskPage from "./pages/risk.js";
import assistant from "./pages/assistant.js";
import reportsPage from "./pages/reports.js";
import team from "./pages/team.js";
import settings from "./pages/settings.js";
import movements from "./pages/movements.js";
import market from "./pages/market.js";

const NAV = [
  ["Resumen", [["/", "globe", "Mercado", market], ["/portafolio", "home", "Mi portafolio", dashboard], ["/cartera", "pie", "Posiciones", portfolio], ["/movimientos", "list", "Movimientos", movements]]],
  ["Investigación", [["/noticias", "news", "Noticias", newsPage], ["/oportunidades", "star", "Oportunidades", opportunities], ["/asistente", "chat", "Asistente IA", assistant]]],
  ["Planificación", [["/estrategia", "compass", "Estrategia y perfil", strategy], ["/simulador", "calc", "Simulador", simulator], ["/riesgos", "shield", "Riesgos", riskPage]]],
  ["Gestión", [["/operaciones", "swap", "Operaciones", operations], ["/informes", "doc", "Informes", reportsPage], ["/equipo", "team", "Equipo y automatización", team], ["/ajustes", "gear", "Ajustes y seguridad", settings]]],
];
const ROUTES = Object.fromEntries(NAV.flatMap(([, items]) => items.map(([p, , t, m]) => [p, { title: t, mod: m }])));

let flags = { read_only: false, kill_switch: false, pending: 0 };

function shell() {
  const navHtml = NAV.map(([sec, items]) => `<div class="nav-sec">${sec}</div><nav class="nav">${items.map(([p, ic, t]) =>
    `<a href="#${p}" data-path="${p}">${icon(ic)}<span>${t}</span>${p === "/operaciones" ? '<span class="badge green" id="pend-badge" hidden></span>' : ""}</a>`).join("")}</nav>`).join("");
  document.getElementById("root").innerHTML = `
  ${state.demo ? '<div class="demo-banner">MODO DEMOSTRACIÓN · DATOS Y EMPRESAS FICTICIOS · NINGUNA CIFRA ES REAL</div>' : ""}
  <div class="app">
    <aside class="sidebar" id="sidebar">
      <a class="brand" href="#/"><div class="brand-mark">RIM</div><div class="brand-name">Rodrigo<span>Investment Management</span></div></a>
      ${navHtml}
      <div class="sidebar-foot">
        <div class="row small muted" id="safety-state"></div>
        <div class="row"><span class="small muted">${esc(state.user || "")}</span>
          <button class="btn ghost sm" id="logout" style="margin-left:auto">${icon("out")} Salir</button></div>
      </div>
    </aside>
    <div class="main">
      <header class="topbar">
        <button class="btn ghost icon-btn menu-btn" id="menu" aria-label="Menú">${icon("menu")}</button>
        <div class="title" id="page-title"></div>
        <div class="spacer"></div>
        <div class="sync-info" id="sync-info" title="Última sincronización de datos"></div>
        <button class="btn sm" id="sync-btn" title="Sincronizar cotizaciones, noticias, riesgos y auditoría">${icon("sync")}<span class="hide-sm">Sincronizar</span></button>
        <button class="btn ghost icon-btn" id="theme-btn" aria-label="Cambiar tema"></button>
        <button class="btn danger sm" id="kill-btn" title="Parada de emergencia: bloquea órdenes, IA y automatizaciones">${icon("stop")}<span class="hide-sm">Parada</span></button>
      </header>
      <main class="content" id="view"></main>
    </div>
  </div>`;
  document.getElementById("logout").onclick = async () => { await api("/auth/logout", { method: "POST" }); state.csrf = null; location.hash = "#/login"; };
  document.getElementById("menu").onclick = () => document.getElementById("sidebar").classList.toggle("open");
  document.getElementById("theme-btn").onclick = toggleTheme;
  document.getElementById("sync-btn").onclick = (e) => busy(e.currentTarget, async () => {
    const r = await api("/sync", { method: "POST", body: { full: false } });
    const bad = Object.entries(r).filter(([, v]) => !v.ok).map(([k]) => k);
    toast(r.skipped ? r.skipped : bad.length ? `Sincronización con incidencias en: ${bad.join(", ")}` : "Sincronización completada", !!bad.length || !!r.skipped);
    route();
  });
  document.getElementById("kill-btn").onclick = killSwitch;
  paintTheme();
}

function paintTheme() { const t = document.documentElement.getAttribute("data-theme"); document.getElementById("theme-btn").innerHTML = icon(t === "dark" ? "sun" : "moon"); }
function toggleTheme() { const t = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", t); localStorage.setItem("rim-theme", t); paintTheme(); route(); }

async function killSwitch() {
  if (!flags.kill_switch) {
    modal({ title: "Parada de emergencia", body: `<p>Se bloquearán inmediatamente la preparación y aprobación de órdenes, el asistente de IA y todas las tareas automáticas.</p>
      <p class="muted small">Las órdenes que ya hayas enviado manualmente a tu bróker no se pueden anular desde aquí: hazlo en tu bróker.</p>`,
      foot: `<button class="btn" data-close>Cancelar</button><button class="btn danger" id="k-on">Activar parada</button>`,
      onMount: (m, close) => m.querySelector("#k-on").onclick = async () => { await api("/safety", { method: "POST", body: { kill_switch: true } }); close(); toast("Parada de emergencia ACTIVADA", true); refreshFlags(); route(); } });
  } else {
    modal({ title: "Reanudar el sistema", body: `<label class="f">Contraseña del titular<input type="password" id="k-pw" autocomplete="current-password"></label>`,
      foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="k-off">Desactivar parada</button>`,
      onMount: (m, close) => m.querySelector("#k-off").onclick = async () => { try { await api("/safety", { method: "POST", body: { kill_switch: false, password: m.querySelector("#k-pw").value } }); close(); toast("Sistema reanudado"); refreshFlags(); route(); } catch (e) { toast(e.message, true); } } });
  }
}

export async function refreshFlags() {
  try {
    const d = await api("/orders?status=pendiente");
    flags = { read_only: d.read_only, kill_switch: d.kill_switch, pending: d.orders.length };
    const b = document.getElementById("pend-badge"); if (b) { b.hidden = !flags.pending; b.textContent = flags.pending; }
    const k = document.getElementById("kill-btn"); if (k) { k.classList.toggle("primary", flags.kill_switch); k.classList.toggle("danger", !flags.kill_switch);
      k.innerHTML = icon(flags.kill_switch ? "sync" : "stop") + `<span class="hide-sm">${flags.kill_switch ? "Reanudar" : "Parada"}</span>`; }
    const s = document.getElementById("safety-state");
    if (s) s.innerHTML = flags.kill_switch ? '<span class="badge red">PARADA ACTIVA</span>' : flags.read_only ? '<span class="badge amber">Solo lectura</span>' : '<span class="badge green">Operativo</span>';
    const st = await api("/dashboard").catch(() => null);
    const si = document.getElementById("sync-info");
    if (st && si) { const ls = st.summary.last_sync; si.innerHTML = `<span class="dot ${!ls ? "off" : (Date.now() - new Date(ls)) > 864e5 ? "warn" : ""}"></span><span class="txt">Sincronizado ${esc(ago(ls))}</span>`;
      si.title = ls ? "Última sincronización: " + new Date(ls).toLocaleString("es-ES") : "Sin sincronizar todavía"; }
  } catch (e) { /* sin sesión */ }
}

async function authScreen(needsSetup) {
  document.getElementById("root").innerHTML = `<div class="auth"><div class="box">
    <div class="brand"><div class="brand-mark">RIM</div><div class="brand-name">Rodrigo<span>Investment Management</span></div></div>
    <div class="card">
      <h2>${needsSetup ? "Configurar titular" : "Acceso privado"}</h2>
      <p class="muted small">${needsSetup ? "Crea la cuenta del titular. La contraseña se guarda cifrada (scrypt) solo en este equipo. Mínimo 12 caracteres con letras y números." : "Plataforma privada en este equipo (localhost)."}</p>
      <form id="auth-form" class="stack" style="margin-top:14px">
        <label class="f">Usuario<input name="u" autocomplete="username" required minlength="3" value="${needsSetup ? "" : ""}"></label>
        <label class="f">Contraseña<input name="p" type="password" autocomplete="${needsSetup ? "new-password" : "current-password"}" required></label>
        ${needsSetup ? '<label class="f">Repite la contraseña<input name="p2" type="password" autocomplete="new-password" required></label>' : ""}
        <button class="btn primary" style="justify-content:center;height:40px">${needsSetup ? "Crear titular y entrar" : "Entrar"}</button>
        <div id="auth-err" class="small neg"></div>
      </form>
    </div>
    ${state.demo ? '<p class="small muted" style="text-align:center;margin-top:12px">Modo demostración con datos ficticios</p>' : ""}
  </div></div>`;
  document.getElementById("auth-form").onsubmit = async (e) => {
    e.preventDefault(); const f = e.target;
    if (needsSetup && f.p.value !== f.p2.value) { document.getElementById("auth-err").textContent = "Las contraseñas no coinciden."; return; }
    try { const r = await api(needsSetup ? "/auth/setup" : "/auth/login", { method: "POST", body: { username: f.u.value, password: f.p.value } });
      state.csrf = r.csrf; state.user = r.username; shell(); location.hash = needsSetup ? "#/estrategia" : "#/"; route(); refreshFlags();
    } catch (err) { document.getElementById("auth-err").textContent = err.message; }
  };
}

let routing = 0;
export async function route() {
  const id = ++routing;
  const hash = location.hash.replace(/^#/, "") || "/";
  if (hash === "/login") { const s = await api("/auth/status"); state.demo = s.demo; return authScreen(s.needs_setup); }
  if (!state.csrf) {
    const s = await api("/auth/status"); state.demo = s.demo;
    if (!s.logged_in) { location.hash = "#/login"; return; }
    const me = await api("/auth/me"); state.csrf = me.csrf; state.user = me.username; shell(); refreshFlags();
  }
  if (!document.getElementById("view")) shell();
  disposeCharts();
  document.querySelectorAll(".modal-bg").forEach((m) => m.remove());   // un diálogo abierto no debe quedarse encima al cambiar de pantalla
  const [path, arg] = hash.startsWith("/activo/") ? ["/activo", decodeURIComponent(hash.slice(8))] : [hash.split("?")[0], null];
  const r = path === "/activo" ? { title: "Activo", mod: asset } : ROUTES[path] || ROUTES["/"];
  document.querySelectorAll(".nav a").forEach((a) => a.classList.toggle("active", a.dataset.path === path));
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("page-title").textContent = r.title;
  document.title = `${r.title} · Rodrigo Investment Management`;
  const view = document.getElementById("view");
  view.innerHTML = '<div class="loader">Cargando…</div>';
  try { await r.mod(view, arg, () => id === routing); view.style.animation = "none"; void view.offsetWidth; view.style.animation = ""; }
  catch (e) { if (id === routing) view.innerHTML = `<div class="notice red">No se pudo cargar esta sección: ${esc(e.message)}</div>`; }
}

window.addEventListener("hashchange", route);
setInterval(() => { if (state.csrf) refreshFlags(); }, 60000);
route();
