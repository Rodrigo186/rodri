import { api, esc, md, toast, dt } from "../core.js";

const SUGGEST = ["¿Cómo está mi cartera?", "¿Qué noticias afectan a mis inversiones?", "¿Por qué ha bajado Nvidia?", "¿Qué riesgos tiene mi cartera?",
  "¿Qué empresas deberíamos investigar?", "¿Cómo quedaría una cartera hipotética con 1.000 € adicionales?", "¿Qué alternativas de diversificación existen?",
  "¿Cómo evolucionaría mi cartera bajo diferentes escenarios?"];

export default async function (view, _arg, alive) {
  const d = await api("/chat");
  if (!alive()) return;
  const st = d.llm, s = st.settings;
  const provLabel = s.provider === "claude_cli" ? "Claude Code (tu sesión local)" : s.provider === "ollama" ? `Ollama · ${s.ollama_model}` : "IA desactivada";
  const avail = s.provider === "claude_cli" ? !!st.claude_cli : s.provider === "ollama" ? st.ollama_models.length > 0 : false;
  view.innerHTML = `<div class="page-head"><div><h1>Asistente de inversión</h1><div class="sub">Responde con el contexto autorizado de la plataforma (cartera, riesgos, noticias, macro y perfil). No puede ejecutar operaciones.</div></div>
    <div class="actions"><select id="prov" style="width:auto"><option value="">${esc(provLabel)}</option><option value="local">Respuesta local (sin IA)</option>
      ${s.provider !== "claude_cli" && st.claude_cli ? '<option value="claude_cli">Claude Code</option>' : ""}${s.provider !== "ollama" && st.ollama_models.length ? '<option value="ollama">Ollama</option>' : ""}</select>
      <button class="btn ghost" id="clear">Borrar conversación</button></div></div>
  ${!avail ? `<div class="notice warn small" style="margin-bottom:12px">${s.provider === "claude_cli" ? "No se encuentra Claude Code en este equipo (comando <code>claude</code>). Instálalo e inicia sesión con tu cuenta, o usa Ollama." : "El proveedor configurado no está disponible."} Mientras tanto se responden localmente las preguntas sobre cartera, riesgos y simulaciones. Configúralo en <a class="link" href="#/ajustes">Ajustes</a>.</div>` : ""}
  <div class="card chat"><div class="chat-log" id="log"></div>
    <div class="chips" id="chips" style="margin-bottom:10px">${SUGGEST.map((q) => `<button class="chip">${esc(q)}</button>`).join("")}</div>
    <form class="chat-input" id="f"><textarea id="m" placeholder="Pregunta sobre tus inversiones… (Enter para enviar, Mayús+Enter salto de línea)"></textarea><button class="btn primary" style="height:48px">Enviar</button></form>
    <div class="xs muted" style="margin-top:6px">Cada consulta a Claude Code consume de tu plan actual de Claude (sin coste adicional). Las respuestas no son asesoramiento financiero; verifica fechas y fuentes.</div></div>`;
  const log = view.querySelector("#log");
  const add = (role, content, meta = "") => { const el = document.createElement("div"); el.className = "msg " + role;
    el.innerHTML = `<div class="who">${role === "user" ? "Tú" : "Director de inversiones"}${meta ? " · " + esc(meta) : ""}</div><div class="md">${role === "user" ? esc(content).replace(/\n/g, "<br>") : md(content)}</div>`;
    log.appendChild(el); log.scrollTop = log.scrollHeight; return el; };
  d.messages.forEach((m) => add(m.role, m.content, m.role === "assistant" ? `${m.provider || ""} · ${dt(m.ts, true)}` : ""));
  if (!d.messages.length) add("assistant", "Hola. Soy el Director de inversiones de **Rodrigo Investment Management**. Puedo analizar tu cartera, noticias, riesgos y escenarios con los datos de la plataforma. ¿En qué te ayudo?");
  const send = async (text) => {
    if (!text.trim()) return;
    add("user", text); view.querySelector("#m").value = "";
    const wait = add("assistant", ""); wait.querySelector(".md").innerHTML = '<span class="typing"><span></span><span></span><span></span></span> <span class="small muted">Analizando…</span>';
    try { const r = await api("/chat", { method: "POST", body: { message: text, provider: view.querySelector("#prov").value || null } });
      wait.remove(); add("assistant", r.answer, r.provider); }
    catch (e) { wait.remove(); toast(e.message, true); }
  };
  view.querySelector("#f").onsubmit = (e) => { e.preventDefault(); send(view.querySelector("#m").value); };
  view.querySelector("#m").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(e.target.value); } };
  view.querySelectorAll(".chip").forEach((c) => c.onclick = () => send(c.textContent));
  view.querySelector("#clear").onclick = async () => { await api("/chat", { method: "DELETE" }); log.innerHTML = ""; toast("Conversación borrada"); };
}
