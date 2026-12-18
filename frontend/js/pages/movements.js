import { api, esc, eur, qty, money, dt, toast, busy, modal, confirmBox, emptyState, SIDE, CASH, sortTable } from "../core.js";

export default async function (view, _arg, alive) {
  const d = await api("/transactions");
  if (!alive()) return;
  view.innerHTML = `<div class="page-head"><div><h1>Movimientos</h1><div class="sub">Fuente de verdad de la cartera: operaciones y movimientos de efectivo registrados. Sincroniza tu bróker importando su extracto en CSV.</div></div>
    <div class="actions"><button class="btn" id="tpl">Descargar plantilla CSV</button><button class="btn" id="imp">Importar CSV</button><button class="btn" id="cash">Movimiento de efectivo</button><button class="btn primary" id="tx">Compra/venta</button></div></div>
  <div class="grid g2">
    <div class="card"><div class="card-head"><h2>Compras y ventas</h2><span class="badge">${d.transactions.length}</span></div>
      <div class="table-wrap"><table class="t" id="t1"><thead><tr><th data-k="date">Fecha</th><th data-k="ticker">Activo</th><th>Tipo</th><th data-k="quantity" class="num">Acciones</th><th data-k="price" class="num">Precio</th><th class="num">Comisión</th><th>Origen</th><th></th></tr></thead><tbody></tbody></table></div></div>
    <div class="card"><div class="card-head"><h2>Efectivo</h2><span class="badge">${d.cash.length}</span></div>
      <div class="table-wrap"><table class="t" id="t2"><thead><tr><th data-k="date">Fecha</th><th data-k="type">Tipo</th><th data-k="amount_eur" class="num">Importe</th><th>Nota</th><th></th></tr></thead><tbody></tbody></table></div></div></div>`;
  sortTable(view.querySelector("#t1"), d.transactions, (t) => `<tr><td>${dt(t.date)}</td><td><a class="link ticker" href="#/activo/${encodeURIComponent(t.ticker)}">${esc(t.ticker)}</a></td>
    <td><span class="badge ${t.side === "buy" ? "green" : "red"}">${SIDE[t.side]}</span></td><td class="num">${qty(t.quantity)}</td><td class="num">${money(t.price, t.currency)}</td><td class="num">${eur(t.fees_eur)}</td>
    <td class="xs muted">${esc(t.source)}</td><td><button class="btn ghost sm" data-dt="${t.id}" title="Eliminar">✕</button></td></tr>`, "date");
  sortTable(view.querySelector("#t2"), d.cash, (c) => `<tr><td>${dt(c.date)}</td><td>${esc(CASH[c.type] || c.type)}${c.ticker ? ` <span class="xs muted">${esc(c.ticker)}</span>` : ""}</td>
    <td class="num ${["withdrawal", "fee", "tax"].includes(c.type) ? "neg" : ""}">${eur(c.amount_eur)}</td><td class="xs muted">${esc(c.note || "")}</td><td><button class="btn ghost sm" data-dc="${c.id}" title="Eliminar">✕</button></td></tr>`, "date");
  if (!d.transactions.length) view.querySelector("#t1 tbody").innerHTML = `<tr><td colspan="8">${emptyState("Sin operaciones", "Importa un CSV o registra una compra.")}</td></tr>`;
  if (!d.cash.length) view.querySelector("#t2 tbody").innerHTML = `<tr><td colspan="5">${emptyState("Sin movimientos de efectivo", "Empieza registrando tus aportaciones.")}</td></tr>`;
  const reload = () => window.dispatchEvent(new HashChangeEvent("hashchange"));
  view.querySelectorAll("[data-dt]").forEach((b) => b.onclick = async () => { if (await confirmBox("Eliminar operación", "Se borrará la operación y se recalculará la cartera. Queda registrado en la auditoría.", "Eliminar", true)) { await api("/transactions/" + b.dataset.dt, { method: "DELETE" }); reload(); } });
  view.querySelectorAll("[data-dc]").forEach((b) => b.onclick = async () => { if (await confirmBox("Eliminar movimiento", "Se borrará el movimiento de efectivo.", "Eliminar", true)) { await api("/cash/" + b.dataset.dc, { method: "DELETE" }); reload(); } });
  view.querySelector("#tpl").onclick = async () => { const t = await api("/import/template"); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([t], { type: "text/csv" })); a.download = "plantilla-movimientos.csv"; a.click(); };
  const today = new Date().toISOString().slice(0, 10);
  view.querySelector("#tx").onclick = () => modal({ title: "Registrar compra o venta ya ejecutada", body: `<p class="small muted">Para operaciones ya realizadas en tu bróker. Para preparar una orden nueva usa Operaciones.</p><div class="form-grid">
      <label class="f">Fecha<input type="date" id="x-d" value="${today}"></label><label class="f">Ticker<input id="x-t"></label>
      <label class="f">Tipo<select id="x-s"><option value="buy">Compra</option><option value="sell">Venta</option></select></label><label class="f">Acciones<input type="number" step="any" id="x-q"></label>
      <label class="f">Precio por acción<input type="number" step="any" id="x-p"></label><label class="f">Divisa<input id="x-c" value="EUR"></label>
      <label class="f">EUR por 1 unidad de divisa<input type="number" step="any" id="x-fx" placeholder="Vacío = BCE"></label><label class="f">Comisiones (€)<input type="number" step="any" id="x-f" value="0"></label>
      <label class="f">Nota<input id="x-n"></label></div>`, foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="x-ok">Guardar</button>`,
    onMount: (m, close) => m.querySelector("#x-ok").onclick = (e) => busy(e.currentTarget, async () => { const g = (s) => m.querySelector(s).value;
      await api("/transactions", { method: "POST", body: { date: g("#x-d"), ticker: g("#x-t"), side: g("#x-s"), quantity: +g("#x-q"), price: +g("#x-p"), currency: g("#x-c").toUpperCase() || "EUR",
        fx_to_eur: g("#x-c").toUpperCase() === "EUR" ? 1 : (g("#x-fx") ? +g("#x-fx") : null), fees_eur: +g("#x-f") || 0, note: g("#x-n") || null } }); close(); toast("Operación registrada"); reload(); }) });
  view.querySelector("#cash").onclick = () => modal({ title: "Movimiento de efectivo", body: `<div class="form-grid"><label class="f">Fecha<input type="date" id="c-d" value="${today}"></label>
      <label class="f">Tipo<select id="c-t">${Object.entries(CASH).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select></label>
      <label class="f">Importe (€)<input type="number" step="any" id="c-a"></label><label class="f">Ticker (dividendos)<input id="c-k"></label><label class="f">Nota<input id="c-n"></label></div>`,
    foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="c-ok">Guardar</button>`,
    onMount: (m, close) => m.querySelector("#c-ok").onclick = (e) => busy(e.currentTarget, async () => { const g = (s) => m.querySelector(s).value;
      await api("/cash", { method: "POST", body: { date: g("#c-d"), type: g("#c-t"), amount_eur: +g("#c-a"), ticker: g("#c-k") || null, note: g("#c-n") || null } }); close(); toast("Movimiento registrado"); reload(); }) });
  view.querySelector("#imp").onclick = () => modal({ title: "Importar movimientos (CSV)", wide: true, body: `<p class="small muted">Formato de la plantilla (separador , o ;). Columnas: fecha, tipo (compra, venta, aportacion, retirada, dividendo, interes, comision, impuesto), ticker, nombre, cantidad, precio, divisa, cambio_eur, comisiones_eur, importe_eur, id_externo, nota. Los duplicados se ignoran automáticamente.</p>
      <input type="file" id="i-f" accept=".csv,text/csv"><div id="i-prev" style="margin-top:12px"></div>`, foot: `<button class="btn" data-close>Cancelar</button><button class="btn primary" id="i-ok" disabled>Importar</button>`,
    onMount: (m, close) => { let text = "";
      m.querySelector("#i-f").onchange = async (e) => { const f = e.target.files[0]; if (!f) return; text = await f.text();
        const r = await api("/import/csv", { method: "POST", body: { text, dry_run: true } });
        m.querySelector("#i-prev").innerHTML = `<div class="notice ${r.errors.length ? "warn" : "green"} small">${r.count} filas válidas${r.errors.length ? ` · ${r.errors.length} errores:<ul>${r.errors.slice(0, 10).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</div>
          <div class="table-wrap" style="max-height:260px;overflow:auto"><table class="t"><tbody>${r.rows.slice(0, 30).map((x) => `<tr><td>${esc(x.date)}</td><td>${esc(x.type)}</td><td>${esc(x.ticker || "")}</td><td class="num">${x.quantity ?? ""}</td><td class="num">${x.price ?? ""}</td><td class="num">${x.amount_eur ?? ""}</td></tr>`).join("")}</tbody></table></div>`;
        m.querySelector("#i-ok").disabled = !r.count; };
      m.querySelector("#i-ok").onclick = (e) => busy(e.currentTarget, async () => { const r = await api("/import/csv", { method: "POST", body: { text } });
        close(); toast(`Importados ${r.added} · duplicados ignorados ${r.duplicates}${r.warnings.length ? " · avisos: " + r.warnings.length : ""}`); reload(); }); } });
}
