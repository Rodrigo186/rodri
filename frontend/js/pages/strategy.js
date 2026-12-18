import { api, esc, eur, pct, num, busy, toast, emptyState } from "../core.js";

export default async function (view, _arg, alive) {
  const [prof, plan] = await Promise.all([api("/profile"), api("/strategy")]);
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
