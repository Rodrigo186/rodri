import { api, esc, eur, pct, num, qty, money, logo, dt, modal, toast, busy, emptyState, SIDE, cls } from "../core.js";

const BADGE = { pendiente: "amber", aprobada_manual: "green", enviada: "green", ejecutada: "", rechazada: "red", cancelada: "red", caducada: "" };

export default async function (view, _arg, alive) {
  const pre = new URLSearchParams(location.hash.split("?")[1] || "");
  const d = await api("/orders");
  if (!alive()) return;
  const b = d.broker;
  const blocked = d.kill_switch || d.read_only;
  view.innerHTML = `<div class="page-head"><div><h1>Gestión de operaciones</h1><div class="sub">Preparación, revisión y autorización de órdenes. Solo contado: sin apalancamiento ni derivados.</div></div>
    <div class="actions"><button class="btn" id="rebal">Proponer rebalanceo</button><button class="btn primary" id="new" ${blocked ? "disabled" : ""}>Nueva orden</button></div></div>
  ${d.trading && !d.trading.real_trading_enabled ? `<div class="notice" style="margin-bottom:14px"><b>Operaciones con dinero real desactivadas.</b> ${esc(d.trading.message)}</div>` : ""}
  ${d.kill_switch ? '<div class="notice red" style="margin-bottom:14px">Parada de emergencia activa: no se pueden preparar ni aprobar órdenes.</div>' : d.read_only ? '<div class="notice warn" style="margin-bottom:14px">Modo solo lectura activo (Ajustes y seguridad).</div>' : ""}
  <div class="grid g-main">
    <div class="card"><div class="card-head"><h2>Órdenes</h2><div class="right"><div class="tabs" id="flt"><button data-s="activas" class="on">Activas</button><button data-s="todas">Historial</button></div></div></div>
      <div id="orders"></div></div>
    <div class="card"><div class="card-head"><h2>Conexión con el bróker</h2></div>
      <div class="small"><b>${esc(b.label)}</b></div><p class="small muted">${esc(b.notes)}</p>
      <dl class="kv small">${Object.entries({ read_balance: "Consultar saldo", read_cash: "Consultar efectivo", read_positions: "Leer inversiones", read_history: "Historial de operaciones",
        import_csv: "Importar CSV", place_orders: "Enviar órdenes", withdrawals: "Retiradas", transfers: "Transferencias", change_credentials: "Modificar credenciales" })
        .map(([k, l]) => `<dt>${l}</dt><dd>${b.capabilities[k] ? '<span class="badge green">Sí</span>' : '<span class="badge">No</span>'}</dd>`).join("")}</dl>
      <div class="sep"></div><h4>Comisiones estimadas</h4><div class="small muted">Fija ${eur(d.fees.fixed_eur)} + ${pct(d.fees.pct)} · cambio de divisa ${pct(d.fees.fx_pct)} · mínimo ${eur(d.fees.min_eur)}. <a class="link" href="#/ajustes">Ajustar</a></div>
      <div class="sep"></div><div class="xs muted">Flujo: preparar → revisión automática (límites, efectivo, duplicados, agente de riesgos) → tu aprobación con contraseña y frase → ejecución en tu bróker → registro de la ejecución real. Las órdenes pendientes caducan a las 72 h.</div></div>
  </div>`;
  let filter = "activas";
  const draw = () => {
    const list = d.orders.filter((o) => filter === "todas" || ["pendiente", "aprobada_manual", "enviada"].includes(o.status));
    view.querySelector("#orders").innerHTML = list.length ? `<div class="table-wrap"><table class="t"><thead><tr><th>#</th><th>Activo</th><th>Operación</th><th class="num">Acciones</th><th class="num">Precio</th><th class="num">Importe</th><th>Estado</th><th></th></tr></thead><tbody>
      ${list.map((o) => `<tr><td class="muted">${o.id}</td><td><div class="asset-cell">${logo(o.ticker)}<div><b class="ticker">${esc(o.ticker)}</b><div class="xs muted">${dt(o.created_at, true)} · ${esc(o.origin)}</div></div></div></td>
        <td><span class="badge ${o.side === "buy" ? "green" : "red"}">${SIDE[o.side]}</span></td><td class="num">${qty(o.quantity)}</td><td class="num">${money(o.limit_price, o.currency)}</td>
        <td class="num">${eur(o.est_total_eur)}<div class="xs muted">+ ${eur(o.est_fees_eur)} com.</div></td><td><span class="badge ${BADGE[o.status] || ""}">${esc(o.status_label)}</span></td>
        <td><div class="row" style="gap:4px;flex-wrap:nowrap"><button class="btn sm" data-rev="${o.id}">Revisar</button>
          ${o.status === "pendiente" ? `<button class="btn sm primary" data-ok="${o.id}" ${blocked ? "disabled" : ""}>Aprobar</button><button class="btn sm danger" data-no="${o.id}">Rechazar</button>` : ""}
          ${o.status === "aprobada_manual" ? `<button class="btn sm primary" data-fill="${o.id}">Registrar ejecución</button><button class="btn sm danger" data-no="${o.id}">Cancelar</button>` : ""}</div></td></tr>`).join("")}</tbody></table></div>`
      : emptyState(filter === "activas" ? "No hay órdenes activas" : "Sin historial", "Pulsa «Nueva orden» para preparar una.");
    view.querySelectorAll("[data-rev]").forEach((x) => x.onclick = () => review(+x.dataset.rev));
    view.querySelectorAll("[data-ok]").forEach((x) => x.onclick = () => approve(+x.dataset.ok));
    view.querySelectorAll("[data-no]").forEach((x) => x.onclick = () => reject(+x.dataset.no));
    view.querySelectorAll("[data-fill]").forEach((x) => x.onclick = () => fill(+x.dataset.fill));
  };
  view.querySelectorAll("#flt button").forEach((x) => x.onclick = () => { filter = x.dataset.s; view.querySelectorAll("#flt button").forEach((y) => y.classList.toggle("on", y === x)); draw(); });
  draw();
  view.querySelector("#new").onclick = () => newOrder({});
  view.querySelector("#rebal").onclick = () => rebalance();
  if (pre.get("ticker") && !blocked) newOrder({ ticker: pre.get("ticker"), quantity: pre.get("cantidad"), rationale: pre.get("motivo") });
}

const reload = () => window.dispatchEvent(new HashChangeEvent("hashchange"));

function detailHtml(p) {
  const errs = p.errors || [], warns = (p.warnings || (p.checks && p.checks.warnings) || []), rev = p.review;
  return `<dl class="kv"><dt>Activo</dt><dd><b>${esc(p.ticker)}</b> ${esc(p.name || "")}</dd><dt>Tipo de operación</dt><dd>${SIDE[p.side]} al contado (orden limitada)</dd>
    <dt>Número de acciones</dt><dd>${qty(p.quantity)}</dd><dt>Precio límite</dt><dd>${money(p.limit_price ?? p.price, p.currency)}</dd>
    <dt>Importe total estimado</dt><dd><b>${eur(p.gross_eur ?? p.est_total_eur)}</b></dd><dt>Comisiones estimadas</dt><dd>${eur(p.fees_eur ?? p.est_fees_eur)}</dd>
    <dt>Efectivo restante</dt><dd class="${cls(p.cash_after_eur)}">${eur(p.cash_after_eur)}</dd></dl>
    ${p.rationale ? `<h4 style="margin-top:12px">Justificación</h4><p class="small">${esc(p.rationale)}</p>` : ""}${p.risks ? `<h4>Riesgos señalados</h4><p class="small">${esc(p.risks)}</p>` : ""}
    <h4 style="margin-top:12px">Distribución resultante</h4><div class="table-wrap"><table class="t"><tbody>${(p.alloc_after || p.allocation_after || []).slice(0, 10).map((a) =>
      `<tr><td>${esc(a.label)}</td><td class="num">${eur(a.value_eur)}</td><td class="num">${pct(a.weight, 1)}</td></tr>`).join("")}</tbody></table></div>
    ${errs.length ? `<div class="notice red small" style="margin-top:10px"><b>Bloqueos:</b><ul>${errs.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>` : ""}
    ${warns.length ? `<div class="notice warn small" style="margin-top:10px"><b>Avisos:</b><ul>${warns.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>` : ""}
    ${rev ? `<div class="notice ${rev.issues.length ? "warn" : "green"} small" style="margin-top:10px"><b>Revisión independiente del agente de riesgos:</b> ${esc(rev.verdict)}
      ${rev.issues.length ? `<ul>${rev.issues.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}</div>` : ""}`;
}

async function newOrder(pre) {
  const ins = await api("/instruments");
  modal({ title: "Preparar orden", wide: true, body: `<div class="form-grid">
      <label class="f">Activo<input id="o-t" list="o-list" value="${esc(pre.ticker || "")}" placeholder="Ticker"><datalist id="o-list">${ins.map((i) => `<option value="${esc(i.ticker)}">${esc(i.name || "")}</option>`).join("")}</datalist></label>
      <label class="f">Operación<select id="o-s"><option value="buy" ${pre.side === "sell" ? "" : "selected"}>Compra</option><option value="sell" ${pre.side === "sell" ? "selected" : ""}>Venta</option></select></label>
      <label class="f">Número de acciones<input id="o-q" type="number" step="any" min="0" value="${esc(pre.quantity || "")}"></label>
      <label class="f">Precio límite (divisa del activo)<input id="o-p" type="number" step="any" min="0" placeholder="Vacío = última cotización"></label></div>
    <div class="form-grid" style="grid-template-columns:1fr 1fr;margin-top:12px"><label class="f">Justificación<textarea id="o-r" rows="2">${esc(pre.rationale || "")}</textarea></label>
      <label class="f">Riesgos<textarea id="o-k" rows="2"></textarea></label></div>
    <div id="o-prev" style="margin-top:14px"></div>`,
    foot: `<button class="btn" data-close>Cancelar</button><button class="btn" id="o-check">Calcular y revisar</button><button class="btn primary" id="o-send" disabled>Enviar a autorización</button>`,
    onMount: (m, close) => {
      const body = () => ({ ticker: m.querySelector("#o-t").value.trim(), side: m.querySelector("#o-s").value, quantity: +m.querySelector("#o-q").value,
        limit_price: m.querySelector("#o-p").value ? +m.querySelector("#o-p").value : null, rationale: m.querySelector("#o-r").value, risks: m.querySelector("#o-k").value });
      m.querySelectorAll("input,select,textarea").forEach((x) => x.addEventListener("input", () => m.querySelector("#o-send").disabled = true));
      m.querySelector("#o-check").onclick = (e) => busy(e.currentTarget, async () => {
        const p = await api("/orders/preview", { method: "POST", body: body() });
        m.querySelector("#o-prev").innerHTML = `<div class="sep"></div>${detailHtml({ ...p, rationale: body().rationale, risks: body().risks })}`;
        m.querySelector("#o-send").disabled = p.errors.length > 0; });
      m.querySelector("#o-send").onclick = (e) => busy(e.currentTarget, async () => {
        const o = await api("/orders", { method: "POST", body: body() }); close(); toast(`Orden #${o.id} preparada: pendiente de tu autorización`); reload(); });
    } });
}

async function review(id) {
  const o = await api("/orders/" + id);
  modal({ title: `Orden #${o.id} · ${o.status_label}`, wide: true, body: detailHtml(o) + `<div class="sep"></div><dl class="kv small"><dt>Creada</dt><dd>${dt(o.created_at, true)}</dd>
    ${o.approved_at ? `<dt>Aprobada</dt><dd>${dt(o.approved_at, true)}</dd>` : ""}${o.executed_at ? `<dt>Ejecución registrada</dt><dd>${dt(o.executed_at, true)} · ${qty(o.fill_quantity)} a ${money(o.fill_price, o.currency)}</dd>` : ""}
    ${o.note ? `<dt>Nota</dt><dd>${esc(o.note)}</dd>` : ""}</dl>` });
}

async function approve(id) {
  const o = await api("/orders/" + id);
  modal({ title: `Autorizar orden #${o.id}`, wide: true, body: `${detailHtml(o)}<div class="sep"></div>
    <div class="notice warn small">Estás autorizando una operación con <b>dinero real</b> como titular. Con la conexión actual (manual), después deberás introducir la orden tú mismo en tu bróker y registrar la ejecución real aquí.</div>
    <div class="form-grid" style="margin-top:12px"><label class="f">Contraseña del titular<input type="password" id="a-pw" autocomplete="current-password"></label>
    <label class="f">Escribe «${esc(o.confirm_phrase)}»<input id="a-ph" autocomplete="off"></label></div>`,
    foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="a-go">Aprobar orden</button>`,
    onMount: (m, close) => m.querySelector("#a-go").onclick = (e) => busy(e.currentTarget, async () => {
      const r = await api(`/orders/${id}/approve`, { method: "POST", body: { password: m.querySelector("#a-pw").value, phrase: m.querySelector("#a-ph").value } });
      close(); toast(r.status === "aprobada_manual" ? `Orden #${id} aprobada. Ejecútala en tu bróker y registra la ejecución.` : `Orden #${id} enviada al bróker.`); reload(); }) });
}

async function reject(id) {
  modal({ title: `Rechazar / cancelar orden #${id}`, body: `<label class="f">Motivo (opcional)<input id="r-m"></label>`,
    foot: `<button class="btn" data-close>Volver</button><button class="btn danger" id="r-go">Confirmar</button>`,
    onMount: (m, close) => m.querySelector("#r-go").onclick = (e) => busy(e.currentTarget, async () => {
      await api(`/orders/${id}/reject`, { method: "POST", body: { reason: m.querySelector("#r-m").value } }); close(); toast("Orden rechazada/cancelada"); reload(); }) });
}

async function fill(id) {
  const o = await api("/orders/" + id);
  modal({ title: `Registrar ejecución real · orden #${id}`, body: `<p class="small muted">Introduce los datos de la confirmación de tu bróker. Solo se registra como ejecutada con estos datos reales.</p>
    <div class="form-grid"><label class="f">Fecha<input type="date" id="f-d" value="${new Date().toISOString().slice(0, 10)}"></label>
    <label class="f">Acciones ejecutadas<input type="number" step="any" id="f-q" value="${o.quantity}"></label>
    <label class="f">Precio de ejecución (${esc(o.currency)})<input type="number" step="any" id="f-p" value="${o.limit_price}"></label>
    <label class="f">Comisiones reales (€)<input type="number" step="any" id="f-c" value="${o.est_fees_eur}"></label>
    <label class="f">Tipo de cambio (EUR por 1 ${esc(o.currency)})<input type="number" step="any" id="f-fx" placeholder="Vacío = BCE del día"></label>
    <label class="f">Referencia del bróker<input id="f-r"></label></div>`,
    foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="f-go">Registrar</button>`,
    onMount: (m, close) => m.querySelector("#f-go").onclick = (e) => busy(e.currentTarget, async () => {
      const g = (s) => m.querySelector(s).value;
      await api(`/orders/${id}/fill`, { method: "POST", body: { date: g("#f-d"), fill_quantity: +g("#f-q"), fill_price: +g("#f-p"), fees_eur: +g("#f-c"), fx_to_eur: g("#f-fx") ? +g("#f-fx") : null, broker_ref: g("#f-r") } });
      close(); toast("Ejecución registrada; cartera actualizada"); reload(); }) });
}

async function rebalance() {
  const r = await api("/rebalance");
  modal({ title: `Rebalanceo hacia cartera ${r.model}`, wide: true, body: `<p class="small muted">${esc(r.note)}</p>
    <div class="table-wrap"><table class="t"><thead><tr><th>Clase</th><th>Vehículo</th><th class="num">Actual</th><th class="num">Objetivo</th><th class="num">Diferencia</th><th></th></tr></thead><tbody>
    ${r.proposals.map((p) => `<tr><td>${esc(p.class)}</td><td>${p.ticker ? `<b class="ticker">${esc(p.ticker)}</b> <span class="xs muted">${esc(p.vehicle)}</span>` : `<span class="small muted">${esc(p.note)}</span>`}</td>
      <td class="num">${p.ticker ? eur(p.current_eur) : ""}</td><td class="num">${eur(p.target_eur)}</td><td class="num ${cls(p.difference_eur)}">${p.ticker ? eur(p.difference_eur) : ""}</td>
      <td>${p.ticker && Math.abs(p.difference_eur) > 50 ? `<button class="btn sm" data-prep="${esc(p.ticker)}" data-side="${p.difference_eur > 0 ? "buy" : "sell"}" data-eur="${Math.abs(p.difference_eur)}">Preparar</button>` : ""}</td></tr>`).join("")}</tbody></table></div>
    ${r.outside_model.length ? `<h4 style="margin-top:12px">Fuera de la cartera modelo</h4><ul class="small">${r.outside_model.map((o) => `<li>${esc(o.ticker)}: ${eur(o.current_eur)}</li>`).join("")}</ul>` : ""}`,
    onMount: (m, close) => m.querySelectorAll("[data-prep]").forEach((b) => b.onclick = async () => {
      const q = await api("/asset/" + encodeURIComponent(b.dataset.prep)).catch(() => null);
      const price = q && q.quote ? q.quote.price : null;
      close(); newOrder({ ticker: b.dataset.prep, side: b.dataset.side, quantity: price ? Math.floor(+b.dataset.eur / price) : "", rationale: `Rebalanceo hacia la cartera ${r.model}.` }); }) });
}
