import { api, esc, eur, pct, num, chart, axis, cssVar, busy, toast, emptyState } from "../core.js";

export default async function (view) {
  view.innerHTML = `<div class="page-head"><div><h1>Simulador de inversiones <span class="sim-tag">SIMULACIÓN</span></h1>
    <div class="sub">Resultados hipotéticos con tus supuestos. No son dinero real, previsiones ni garantías.</div></div></div>
  <div class="grid g-main">
    <div class="card"><div class="card-head"><h2>Evolución simulada</h2><div class="right"><div class="tabs" id="mode"><button data-m="nom" class="on">Nominal</button><button data-m="real">Real (descontada inflación)</button></div></div></div>
      <div class="chart lg" id="sim"></div>
      <div class="grid g3" id="res" style="margin-top:12px"></div>
      <div class="xs muted" id="mc" style="margin-top:10px"></div></div>
    <div class="card"><div class="card-head"><h2>Hipótesis</h2></div>
      <form id="f" class="stack">
        <div class="form-grid" style="grid-template-columns:1fr 1fr">
          <label class="f">Capital inicial (€)<input name="initial" type="number" min="0" step="100" value="10000"></label>
          <label class="f">Aportación mensual (€)<input name="monthly" type="number" min="0" step="10" value="300"></label>
          <label class="f">Duración (años)<input name="years" type="number" min="1" max="60" value="20"></label>
          <label class="f">Inflación anual (%)<input name="inflation" type="number" step="0.1" value="2"></label>
          <label class="f">Rentabilidad desfavorable (%)<input name="r_bad" type="number" step="0.1" value="2"></label>
          <label class="f">Rentabilidad central (%)<input name="r_mid" type="number" step="0.1" value="6"></label>
          <label class="f">Rentabilidad favorable (%)<input name="r_good" type="number" step="0.1" value="8.5"></label>
          <label class="f">Volatilidad anual (%)<input name="volatility" type="number" step="0.5" value="15"><span class="help">Para la simulación Monte Carlo</span></label>
          <label class="f">Comisión anual / TER (%)<input name="ter" type="number" step="0.01" value="0.2"></label>
          <label class="f">Comisión por aportación (%)<input name="fee_pct" type="number" step="0.01" value="0"></label>
          <label class="f">Comisión fija por aportación (€)<input name="fee_fixed" type="number" step="0.1" value="0"></label>
          <label class="f">Simulaciones Monte Carlo<input name="runs" type="number" min="100" max="5000" step="100" value="1000"></label>
        </div>
        <button class="btn primary" style="justify-content:center">Simular</button>
        <div class="xs muted">Rentabilidades nominales anuales antes de impuestos. Referencia histórica aproximada (no garantizada): renta variable global 5-8 %, renta fija 2-4 %, monetario ≈ tipo del BCE.</div>
      </form></div>
  </div>
  <div class="card" style="margin-top:16px"><div class="card-head"><h2>Simulación histórica de una cartera <span class="sim-tag">SIMULACIÓN</span></h2></div>
    <form id="bt" class="row" style="align-items:flex-end;gap:10px;flex-wrap:wrap">
      <label class="f" style="flex:2;min-width:260px">Activos y pesos<input name="w" value="VWCE.DE:60, AAPL:20, IBE.MC:20" placeholder="TICKER:peso, TICKER:peso"><span class="help">Tickers de tu universo (con históricos sincronizados). Los pesos se normalizan.</span></label>
      <label class="f" style="width:110px">Años<input name="years" type="number" min="1" max="10" value="5"></label>
      <label class="f" style="width:140px">Capital (€)<input name="initial" type="number" min="100" value="10000"></label>
      <label class="f" style="width:170px">Rebalanceo<select name="reb"><option value="anual">Anual</option><option value="no">Sin rebalanceo</option></select></label>
      <label class="f" style="width:170px">Índice de referencia<input name="bench" placeholder="automático"><span class="help">Ticker de un ETF índice</span></label>
      <button class="btn primary">Simular con precios históricos</button>
      <details style="flex-basis:100%" id="bt-adv"><summary class="small" style="cursor:pointer">Dividendos, comisiones e impuestos <span class="muted">(activados por defecto)</span></summary>
        <div class="row" style="gap:18px;margin:10px 0;flex-wrap:wrap">
          <label class="small"><input type="checkbox" name="dividends" checked style="width:auto"> Reinvertir dividendos</label>
          <label class="small"><input type="checkbox" name="costs" checked style="width:auto"> Comisiones y deslizamiento</label>
          <label class="small"><input type="checkbox" name="taxes" checked style="width:auto"> IRPF del ahorro (19-30 %)</label></div>
        <div class="form-grid" style="grid-template-columns:repeat(auto-fit,minmax(170px,1fr))">
          <label class="f">Comisión fija por operación (€)<input name="fee_fixed" type="number" min="0" step="0.1" placeholder="de Ajustes"></label>
          <label class="f">Comisión sobre el importe (%)<input name="fee_pct" type="number" min="0" step="0.01" placeholder="de Ajustes"></label>
          <label class="f">Cambio de divisa (%)<input name="fee_fx" type="number" min="0" step="0.01" placeholder="de Ajustes"></label>
          <label class="f">Deslizamiento (%)<input name="fee_slip" type="number" min="0" step="0.01" placeholder="0,05"></label></div>
        <div class="xs muted" style="margin-top:6px">Vacío = se usa el modelo de comisiones de Ajustes. El IRPF se liquida al cambiar de año sobre plusvalías realizadas y dividendos.</div></details></form>
    <div id="bt-out" style="margin-top:12px"></div></div>`;
  let data = null, mode = "nom", c = null;
  const draw = () => {
    if (!data) return;
    const sc = data.scenarios, mc = data.monte_carlo.years, real = mode === "real";
    const k = real ? "real_value" : "value";
    const opt = { grid: { left: 8, right: 12, top: 36, bottom: 30, containLabel: true },
      legend: { top: 0, textStyle: { color: cssVar("--text-2"), fontSize: 11 } }, tooltip: { trigger: "axis", valueFormatter: (v) => eur(v, 0) },
      xAxis: { type: "category", data: sc.central.yearly.map((y) => "Año " + y.month / 12), ...axis({ splitLine: { show: false } }) },
      yAxis: { type: "value", ...axis({ axisLabel: { color: cssVar("--chart-axis"), fontSize: 11, formatter: (v) => (v / 1000).toLocaleString("es-ES") + " k€" } }) },
      series: [
        { name: "Banda P10-P90 (Monte Carlo)", type: "line", data: mc.map((y) => real ? y.p10_real : y.p10), stack: "band", lineStyle: { opacity: 0 }, showSymbol: false, itemStyle: { color: cssVar("--accent-soft") } },
        { name: "Banda P10-P90 (Monte Carlo)", type: "line", data: mc.map((y) => (real ? y.p90_real - y.p10_real : y.p90 - y.p10)), stack: "band", lineStyle: { opacity: 0 }, showSymbol: false,
          areaStyle: { color: cssVar("--accent-soft") }, tooltip: { show: false } },
        { name: "Favorable", type: "line", data: sc.favorable.yearly.map((y) => y[k]), showSymbol: false, lineStyle: { width: 1.5, color: cssVar("--accent") }, itemStyle: { color: cssVar("--accent") } },
        { name: "Central", type: "line", data: sc.central.yearly.map((y) => y[k]), showSymbol: false, lineStyle: { width: 2.5, color: cssVar("--text") }, itemStyle: { color: cssVar("--text") } },
        { name: "Desfavorable", type: "line", data: sc.desfavorable.yearly.map((y) => y[k]), showSymbol: false, lineStyle: { width: 1.5, color: cssVar("--neg") }, itemStyle: { color: cssVar("--neg") } },
        { name: "Aportado", type: "line", data: sc.central.yearly.map((y) => y.contributed), showSymbol: false, lineStyle: { width: 1.2, type: "dashed", color: cssVar("--muted") }, itemStyle: { color: cssVar("--muted") } }] };
    if (c) c.setOption(opt, true); else c = chart(view.querySelector("#sim"), opt);
    view.querySelector("#res").innerHTML = ["desfavorable", "central", "favorable"].map((n) => { const f = sc[n].final;
      return `<div class="card kpi" style="box-shadow:none"><div class="label">${n[0].toUpperCase() + n.slice(1)} · ${pct(sc[n].annual_return, 1)} anual</div>
        <div class="value">${eur(real ? f.real_value : f.value, 0)}</div><div class="delta muted">Aportado ${eur(f.contributed, 0)} · comisiones ${eur(f.fees, 0)}</div>
        <div class="hint">${real ? "En euros de hoy" : `En euros de hoy: ${eur(f.real_value, 0)}`}</div></div>`; }).join("");
    const m = data.monte_carlo;
    view.querySelector("#mc").innerHTML = `Monte Carlo (${m.runs} simulaciones, semilla ${m.seed}): mediana final ${eur(mc[mc.length - 1].p50, 0)}; P10 ${eur(mc[mc.length - 1].p10, 0)}; P90 ${eur(mc[mc.length - 1].p90, 0)}.
      Probabilidad de terminar por debajo de lo aportado: <b>${pct(m.prob_below_contributed, 1)}</b>. Caída máxima mediana durante el periodo: ${pct(m.median_max_drawdown, 0)} (P10: ${pct(m.p10_max_drawdown, 0)}).
      Modelo lognormal con rentabilidad central y volatilidad indicadas; los mercados reales tienen colas más gruesas. ${esc(data.disclaimer)}`;
  };
  const run = async (btn) => busy(btn, async () => {
    const f = view.querySelector("#f"), v = (n) => parseFloat(f[n].value) || 0;
    data = await api("/simulate", { method: "POST", body: { initial: v("initial"), monthly: v("monthly"), years: v("years"), inflation: v("inflation") / 100,
      ter: v("ter") / 100, contribution_fee_pct: v("fee_pct") / 100, contribution_fee_fixed: v("fee_fixed"), volatility: v("volatility") / 100, runs: v("runs"),
      returns: { desfavorable: v("r_bad") / 100, central: v("r_mid") / 100, favorable: v("r_good") / 100 } } });
    draw(); });
  view.querySelector("#f").onsubmit = (e) => { e.preventDefault(); run(e.submitter); };
  view.querySelectorAll("#mode button").forEach((b) => b.onclick = () => { mode = b.dataset.m; view.querySelectorAll("#mode button").forEach((x) => x.classList.toggle("on", x === b)); draw(); });
  try { const p = await api("/profile"); const f = view.querySelector("#f");
    if (p.budget_eur) f.initial.value = Math.max(0, (+p.budget_eur) - (+p.liquidity_reserve_eur || 0)); if (p.monthly_eur) f.monthly.value = p.monthly_eur; if (p.horizon_years) f.years.value = p.horizon_years; } catch (e) {}
  run(null);
  const bt = view.querySelector("#bt");
  bt.onsubmit = (e) => { e.preventDefault(); busy(bt.querySelector("button"), async () => {
    const weights = {}; bt.w.value.split(",").map((s) => s.trim()).filter(Boolean).forEach((s) => { const [k, v] = s.split(":"); weights[k.trim().toUpperCase()] = parseFloat((v || "1").replace(",", ".")) || 0; });
    const fees = {}; for (const [n, key, div] of [["fee_fixed", "fixed_eur", 1], ["fee_pct", "pct", 100], ["fee_fx", "fx_pct", 100], ["fee_slip", "slippage_pct", 100]]) if (bt[n].value !== "") fees[key] = +bt[n].value / div;
    const r = await api("/backtest", { method: "POST", body: { weights, years: +bt.years.value, initial: +bt.initial.value, rebalance: bt.reb.value,
      dividends: bt.dividends.checked, costs: bt.costs.checked, taxes: bt.taxes.checked, fees: Object.keys(fees).length ? fees : null, benchmark: bt.bench.value.trim().toUpperCase() || "auto" } });
    const out = view.querySelector("#bt-out");
    if (!r.available) { out.innerHTML = emptyState("No se puede simular", r.reason || ""); return; }
    const B = r.benchmark, C = r.costs || {}, O = r.options || {};
    out.innerHTML = `<div class="grid g4"><div class="card kpi"><div class="label">Valor final simulado</div><div class="value">${eur(r.final, 0)}</div><div class="hint">desde ${eur(r.initial, 0)} · ${esc(r.start)} → ${esc(r.end)}${O.taxes ? `<br>tras vender todo y pagar IRPF: <b>${eur(r.final_after_liquidation, 0)}</b>` : ""}</div></div>
      <div class="card kpi"><div class="label">Rentabilidad anualizada</div><div class="value ${r.cagr >= 0 ? "pos" : "neg"}">${pct(r.cagr, 1, true)}</div><div class="hint">total ${pct(r.total_return, 1, true)}${B ? ` · índice ${pct(B.cagr, 1, true)} anual` : ""}${r.excess_cagr != null ? `<br>diferencia frente al índice: <b class="${r.excess_cagr >= 0 ? "pos" : "neg"}">${pct(r.excess_cagr, 1, true)}</b> anual` : ""}</div></div>
      <div class="card kpi"><div class="label">Sharpe · Sortino</div><div class="value">${num(r.sharpe, 2)} · ${num(r.sortino, 2)}</div><div class="hint">volatilidad ${pct(r.volatility, 1)}${B ? ` · índice: Sharpe ${num(B.sharpe, 2)}, volat. ${pct(B.volatility, 1)}` : ""}</div></div>
      <div class="card kpi"><div class="label">Caída máxima</div><div class="value neg">${pct(r.max_drawdown, 1)}</div><div class="hint">peor caída desde un máximo · Calmar ${num(r.calmar, 2)}${B ? `<br>índice ${pct(B.max_drawdown, 1)}` : ""}</div></div></div>
      <div class="chart" id="bt-chart" style="margin-top:10px"></div>
      <div class="small" style="margin-top:6px">Por año: ${r.yearly.map((y) => `${esc(y.year)} <span class="${y.return >= 0 ? "pos" : "neg"}">${pct(y.return, 1, true)}</span>`).join(" · ")}
        ${(r.halves || []).length === 2 ? ` · <span class="muted">primera mitad ${pct(r.halves[0].cagr, 1, true)} anual, segunda mitad ${pct(r.halves[1].cagr, 1, true)}</span>` : ""}</div>
      <div class="small" style="margin-top:6px">Costes: comisiones y deslizamiento <b>${eur(C.fees_eur, 0)}</b> en ${C.trades ?? 0} operaciones · IRPF pagado <b>${eur(C.taxes_paid_eur, 0)}</b> · dividendos cobrados ${eur(C.dividends_eur, 0)}
        ${O.taxes ? ` · IRPF pendiente si vendieras hoy ${eur(C.liquidation_tax_eur, 0)}` : ""}${r.cost_drag_cagr != null && r.gross ? ` · sin costes ni impuestos habría sido ${pct(r.gross.cagr, 1, true)} anual (te restan ${pct(r.cost_drag_cagr, 2)} al año)` : ""}</div>
      ${!B ? `<div class="notice small" style="margin-top:8px">Sin índice de referencia: ${esc(r.benchmark_note || "no hay un ETF índice con histórico sincronizado. Añade uno (p. ej. VWCE) en Oportunidades o escribe su ticker arriba.")}</div>` : ""}
      ${r.period_note ? `<div class="notice warn small" style="margin-top:8px">${esc(r.period_note)}</div>` : ""}
      ${(r.warnings || []).length ? `<h4 style="margin-top:12px">Antes de fiarte de este resultado</h4><div class="stack" style="margin-top:6px">${r.warnings.map((w) => `<div class="alert-item ${esc(w.level)}"><div class="small">${esc(w.text)}</div></div>`).join("")}</div>` : ""}
      <details style="margin-top:10px"><summary class="small" style="cursor:pointer">Hipótesis de la simulación</summary><ul class="xs muted" style="margin:6px 0 0;padding-left:18px">${(r.assumptions || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>
      <div class="xs muted" style="margin-top:6px">${esc(r.note)} Pesos: ${Object.entries(r.weights).map(([k, v]) => `${esc(k)} ${pct(v, 0)}`).join(", ")}.</div>`;
    const line = (name, data, color, extra = {}) => ({ name, type: "line", showSymbol: false, data, lineStyle: { width: 1.8, color, ...extra }, itemStyle: { color } });
    chart(out.querySelector("#bt-chart"), { grid: { left: 8, right: 12, top: 30, bottom: 8, containLabel: true }, legend: { top: 0, textStyle: { color: cssVar("--text-2"), fontSize: 11 } },
      tooltip: { trigger: "axis", valueFormatter: (v) => eur(v, 0) },
      xAxis: { type: "time", ...axis({ splitLine: { show: false } }) }, yAxis: { type: "value", scale: true, ...axis() },
      series: [line("Tu cartera", r.curve, cssVar("--accent"))].concat(B && B.curve ? [line(`Índice (${B.ticker})`, B.curve, cssVar("--muted"), { width: 1.3, type: "dashed" })] : []) });
  }); };
}
