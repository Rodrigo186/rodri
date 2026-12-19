import { api, esc, eur, pct, num, busy, toast, emptyState } from "../core.js";

export default async function (view, _arg, alive) {
  const [prof, plan, cs] = await Promise.all([api("/profile"), api("/strategy"), api("/core-satellite")]);
  if (!alive()) return;
  const set = Object.keys(prof).length > 0;
  view.innerHTML = `<div class="page-head"><div><h1>Estrategia y perfil de inversor</h1><div class="sub">Perfil y carteras modelo para la parte estructural del patrimonio (1 a 30 años), con hipótesis explícitas; no garantizan rendimientos. Las oportunidades a corto y medio plazo se investigan en <a class="link" href="#/oportunidades">Oportunidades</a>.</div></div></div>
  <div class="card"><div class="card-head"><h2>Tu perfil</h2><div class="right">${set ? '<span class="badge green">Guardado</span>' : '<span class="badge amber">Pendiente</span>'}</div></div>
    <form id="pf" class="stack"><div class="form-grid">
      <label class="f">Presupuesto disponible (€)<input name="budget_eur" type="number" min="0" step="100" value="${esc(prof.budget_eur ?? "")}" placeholder="p. ej. 20000"></label>
      <label class="f">Aportación mensual (€)<input name="monthly_eur" type="number" min="0" step="10" value="${esc(prof.monthly_eur ?? "")}"></label>
      <label class="f">Horizonte temporal (años)<select name="horizon_years">${[1, 2, 3, 5, 10, 15, 20, 25, 30].map((y) => `<option ${+prof.horizon_years === y ? "selected" : ""}>${y}</option>`).join("")}</select></label>
      <label class="f">Tolerancia al riesgo<select name="risk_tolerance">${["baja", "media", "alta"].map((r) => `<option ${prof.risk_tolerance === r ? "selected" : ""}>${r}</option>`).join("")}</select>
        <span class="help">Alta: aceptas caídas del 40-55 % sin vender.</span></label>
      <label class="f">Reserva de liquidez (€)<input name="liquidity_reserve_eur" type="number" min="0" step="100" value="${esc(prof.liquidity_reserve_eur ?? "")}"><span class="help">Dinero que no se invierte (emergencias).</span></label>
      <label class="f">Cartera objetivo<select name="model"><option value="">Según encaje</option>${["conservadora", "equilibrada", "agresiva"].map((m) => `<option ${prof.model === m ? "selected" : ""}>${m}</option>`).join("")}</select></label>
    </div>
    <div class="form-grid" style="grid-template-columns:1fr 1fr">
      <label class="f">Objetivos financieros<textarea name="goals" rows="2" placeholder="Jubilación, vivienda, independencia financiera…">${esc(prof.goals ?? "")}</textarea></label>
      <label class="f">Inversiones actuales fuera de esta plataforma<textarea name="current_investments" rows="2" placeholder="Plan de pensiones, vivienda, depósitos…">${esc(prof.current_investments ?? "")}</textarea></label></div>
    <div class="row"><button class="btn primary">Guardar perfil</button><span class="xs muted">Se guarda solo en este equipo. Lo usan las carteras modelo, el asistente y el agente de riesgos.</span></div></form></div>
  ${coreSat(cs)}
  <div class="row" style="margin:22px 0 12px"><h2>Carteras hipotéticas</h2><span class="sim-tag">HIPÓTESIS</span>
    <span class="small muted">Capital invertible ${eur(plan.investable_eur, 0)} (presupuesto − reserva) · aportación ${eur(plan.monthly_eur, 0)}/mes · horizonte ${plan.horizon_years} años</span></div>
  <div class="notice small" style="margin-bottom:14px">Encaje orientativo según tu perfil: <b>${esc(plan.fit)}</b>. ${esc(plan.fit_note)}</div>
  <div class="grid g3">${plan.models.map((m) => modelCard(m, plan)).join("")}</div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Comparativa de escenarios</h2><div class="right"><span class="small muted">Valor nominal estimado (entre paréntesis, en euros de hoy con inflación ${pct(plan.inflation, 0)})</span></div></div>
    <div class="table-wrap"><table class="t"><thead><tr><th>Horizonte</th>${plan.models.map((m) => `<th class="num" colspan="3">${esc(m.label)}</th>`).join("")}</tr>
      <tr><th></th>${plan.models.map(() => '<th class="num">Desfav.</th><th class="num">Central</th><th class="num">Favor.</th>').join("")}</tr></thead><tbody>
      ${Object.keys(plan.models[0].horizons).map((y) => `<tr><td>${y} años <div class="xs muted">aportado ${eur(plan.models[0].horizons[y].central.contributed, 0)}</div></td>${plan.models.map((m) =>
        ["desfavorable", "central", "favorable"].map((k) => `<td class="num">${eur(m.horizons[y][k].value, 0)}<div class="xs muted">(${eur(m.horizons[y][k].real_value, 0)})</div></td>`).join("")).join("")}</tr>`).join("")}
    </tbody></table></div></div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Hipótesis utilizadas</h2></div>
    <div class="table-wrap"><table class="t"><thead><tr><th>Clase de activo</th><th class="num">Rent. desfavorable</th><th class="num">Central</th><th class="num">Favorable</th><th class="num">Volatilidad</th><th class="num">Caída histórica aprox.</th></tr></thead><tbody>
    ${Object.values(plan.assumptions).map((a) => `<tr><td>${esc(a.name)}</td><td class="num">${pct(a.returns[0], 1)}</td><td class="num">${pct(a.returns[1], 1)}</td><td class="num">${pct(a.returns[2], 1)}</td><td class="num">${pct(a.volatility, 0)}</td><td class="num">${pct(a.drawdown, 0)}</td></tr>`).join("")}</tbody></table></div>
    <div class="xs muted" style="margin-top:8px">${esc(plan.disclaimer)} Correlaciones simplificadas (RV-RV 0,8; RV-RF 0,1). Vehículos de ejemplo: verifica ISIN, TER y disponibilidad en el KID y en tu bróker. En España, los fondos indexados permiten traspasos sin tributar; los ETF no.</div></div>`;
  view.querySelector("#pf").onsubmit = (e) => { e.preventDefault(); busy(e.submitter, async () => {
    const f = e.target, body = {}; for (const el of f.elements) if (el.name) body[el.name] = el.type === "number" ? (el.value === "" ? null : +el.value) : el.name === "horizon_years" ? +el.value : el.value;
    await api("/profile", { method: "PUT", body }); toast("Perfil guardado"); window.dispatchEvent(new HashChangeEvent("hashchange")); }); };
}

function modelCard(m, plan) {
  const s = m.stats;
  return `<div class="card" ${plan.fit === m.key ? 'style="border-color:var(--accent-line)"' : ""}><div class="card-head"><h2>${esc(m.label)}</h2><div class="right">${plan.fit === m.key ? '<span class="badge green">Encaje con tu perfil</span>' : ""}</div></div>
    <div class="small muted" style="margin-bottom:10px">${esc(m.suitable_for)}</div>
    <div class="table-wrap"><table class="t"><tbody>${m.lines.map((l) => `<tr><td style="white-space:normal"><b>${pct(l.weight, 0)}</b> ${esc(l.class_name)}
      <div class="xs muted">${esc(l.vehicle.name)}${l.vehicle.isin ? " · " + esc(l.vehicle.isin) : ""}${l.vehicle.ter ? " · TER " + pct(l.vehicle.ter) : ""}</div></td>
      <td class="num">${eur(l.amount_eur, 0)}<div class="xs muted">${eur(l.monthly_eur, 0)}/mes</div></td></tr>`).join("")}</tbody></table></div>
    <dl class="kv" style="margin-top:12px"><dt>Rentabilidad anual (desf./central/fav.)</dt><dd>${pct(s.ret_desfavorable, 1)} / ${pct(s.ret_central, 1)} / ${pct(s.ret_favorable, 1)}</dd>
      <dt>Volatilidad estimada</dt><dd>${pct(s.volatility, 1)}</dd><dt>Caída tipo crisis</dt><dd class="neg">${pct(s.historical_like_drawdown, 0)} (${eur(m.worst_case_loss_eur, 0)})</dd>
      <dt>Coste anual (TER ponderado)</dt><dd>${pct(m.weighted_ter)} · ${eur(m.annual_cost_eur, 0)}/año</dd>
      <dt>Prob. acabar bajo lo aportado (${plan.horizon_years}a)</dt><dd>${pct(m.monte_carlo.prob_below_contributed, 1)}</dd></dl>
    <h4 style="margin-top:12px">Riesgos</h4><ul class="small" style="margin:6px 0 0;padding-left:18px">${m.risks.map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>`;
}

function coreSat(cs) {
  const pol = cs.policy, has = cs.total_eur > 0, lim = pol.max_satellite_pct;
  const seg = (w, color, label) => w > 0.001 ? `<i title="${label} ${pct(w, 1)}" style="width:${(w * 100).toFixed(2)}%;background:${color}"></i>` : "";
  const sat = cs.positions.filter((p) => p.bucket === "satelite"), core = cs.positions.filter((p) => p.bucket === "nucleo");
  const list = (rows) => rows.length ? rows.map((p) => `<a class="badge" href="#/activo/${encodeURIComponent(p.ticker)}">${esc(p.ticker)} ${pct(p.weight, 1)}</a>`).join(" ") : '<span class="muted">ninguna</span>';
  return `<div class="card" style="margin-top:16px"><div class="card-head"><h2>Núcleo y satélite</h2><div class="right">${has ? (cs.within_limits ? '<span class="badge green">Dentro de los límites</span>' : '<span class="badge amber">Límites superados</span>') : ""}</div></div>
    <div class="small muted" style="margin-bottom:12px">El <b>núcleo</b> son ETF o fondos indexados amplios y baratos para el largo plazo: no se vende por caídas del mercado. El <b>satélite</b> son las ideas concretas de corto y medio plazo (acciones, ETF sectoriales), con un tope sobre el patrimonio y otro por idea. Así un error en una idea no compromete el conjunto.</div>
    ${has ? `<div class="cs-bar">${seg(cs.core_pct, "var(--accent)", "Núcleo")}${seg(cs.satellite_pct, "var(--warn)", "Satélite")}${seg(cs.cash_pct, "var(--border-2)", "Efectivo")}<b style="left:${((1 - lim) * 100).toFixed(2)}%" title="A partir de aquí empieza el máximo permitido para el satélite"></b></div>
      <div class="grid g4" style="margin-top:12px">
        <div class="kpi"><div class="label"><span class="dot" style="background:var(--accent);box-shadow:none"></span>Núcleo</div><div class="value">${pct(cs.core_pct, 1)}</div><div class="hint">${eur(cs.core_eur, 0)} · objetivo: al menos ${pct(1 - lim, 0)} una vez invertido el efectivo</div></div>
        <div class="kpi"><div class="label"><span class="dot" style="background:var(--warn);box-shadow:none"></span>Satélite</div><div class="value ${cs.satellite_pct > lim + 1e-9 ? "neg" : ""}">${pct(cs.satellite_pct, 1)}</div><div class="hint">${eur(cs.satellite_eur, 0)} · límite ${pct(lim, 0)} (${esc(pol.source)})</div></div>
        <div class="kpi"><div class="label"><span class="dot" style="background:var(--border-2);box-shadow:none"></span>Efectivo</div><div class="value">${pct(cs.cash_pct, 1)}</div><div class="hint">${eur(cs.cash_eur, 0)} sin invertir</div></div>
        <div class="kpi"><div class="label">Margen para nuevas ideas</div><div class="value">${eur(cs.satellite_room_eur, 0)}</div><div class="hint">como mucho ${eur(cs.satellite_position_max_eur, 0)} por idea (${pct(pol.max_satellite_position_pct, 0)})</div></div></div>
      <div class="small" style="margin-top:12px"><span class="muted">En el núcleo:</span> ${list(core)} &nbsp; <span class="muted">En el satélite:</span> ${list(sat)}</div>
      ${cs.breaches.length ? `<div class="stack" style="margin-top:12px">${cs.breaches.map((b) => `<div class="alert-item ${esc(b.level)}"><div><div class="small">${esc(b.message)}</div><div class="meta">nivel ${esc(b.level)}</div></div></div>`).join("")}</div>` : ""}`
      : `<div class="notice small">Todavía no hay patrimonio registrado. Introduce tu presupuesto en <a class="link" href="#/portafolio">Mi portafolio</a> y aquí verás cuánto corresponde al núcleo y cuánto margen tienes para ideas.</div>`}
    <h4 style="margin-top:16px">Núcleo propuesto · cartera ${esc(cs.plan.model_label.toLowerCase())} <span class="sim-tag">PROPUESTA</span></h4>
    <div class="table-wrap" style="margin-top:6px"><table class="t"><thead><tr><th>Clase de activo</th><th>Vehículo de ejemplo</th><th class="num">TER</th><th class="num">Peso en el núcleo</th><th class="num">Mínimo sobre el patrimonio</th><th class="num">Importe mínimo</th></tr></thead><tbody>
      ${cs.plan.lines.map((l) => `<tr><td style="white-space:normal">${esc(l.class_name)}</td><td style="white-space:normal">${esc(l.vehicle.name)}<div class="xs muted">${l.vehicle.ticker ? esc(l.vehicle.ticker) + " · " : ""}${l.vehicle.isin ? "ISIN " + esc(l.vehicle.isin) : ""}</div></td>
        <td class="num">${pct(l.vehicle.ter)}</td><td class="num">${pct(l.weight_in_core, 0)}</td><td class="num">${pct(l.weight_min_total, 0)}</td><td class="num">${has ? eur(l.amount_min_eur, 0) : "n/d"}</td></tr>`).join("")}</tbody></table></div>
    <div class="xs muted" style="margin-top:8px">Coste anual ponderado del núcleo: ${pct(cs.plan.weighted_ter)} (límite fijado: ${pct(pol.max_core_ter)}). ${esc(cs.plan.note)} Los límites del satélite se cambian en <a class="link" href="#/riesgos">Riesgos</a>; las alertas aparecen allí y, cuando se ejecuta el agente de riesgos, también en el panel de alertas.</div></div>`;
}
