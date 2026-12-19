"""Métricas ajustadas al riesgo, puntuación por horizonte y simulación histórica (Fase 3)."""
import math
from datetime import date, timedelta

import pytest

from rim import finance, risk, technical

HOY = date.today()


def _fechas(n):
    return [(HOY - timedelta(days=n - i)).isoformat() for i in range(n)]


def _serie(rets, base=100.0):
    v, out = base, [base]
    for r in rets:
        v *= 1 + r
        out.append(v)
    return list(zip(_fechas(len(out)), out))


def test_sharpe_sortino_calmar_frente_a_calculo_manual():
    rets = [0.02 if i % 2 else -0.01 for i in range(300)]
    pts = _serie(rets)
    rf = 0.03
    m = technical.risk_metrics(pts, rf)
    media = sum(rets) / len(rets)
    sd = math.sqrt(sum((r - media) ** 2 for r in rets) / (len(rets) - 1))
    exc = media - rf / 252
    down = math.sqrt(sum(min(r - rf / 252, 0) ** 2 for r in rets) / len(rets))
    assert m["volatility"] == pytest.approx(sd * math.sqrt(252))
    assert m["sharpe"] == pytest.approx(exc * 252 / (sd * math.sqrt(252)))
    assert m["sortino"] == pytest.approx(exc * 252 / (down * math.sqrt(252)))
    assert m["sortino"] > m["sharpe"]                       # solo penaliza las caídas
    assert m["max_drawdown"] == pytest.approx(-0.01)
    assert m["calmar"] == pytest.approx(m["ann_return"] / 0.01)
    # serie sin variación: no hay riesgo que medir, los ratios no se inventan
    plano = technical.risk_metrics(_serie([0.0] * 200))
    assert plano["sharpe"] is None and plano["sortino"] is None and plano["calmar"] is None
    assert technical.risk_metrics(_serie([0.01] * 50))["available"] is False


def test_beta_y_correlacion_con_indice_y_cartera():
    rb = [0.01 * math.sin(i * 0.7) + 0.0005 for i in range(400)]
    indice = _serie(rb)
    doble = _serie([2 * r for r in rb])
    inverso = _serie([-r for r in rb])
    m = technical.risk_metrics(doble, 0.0, indice, inverso)
    assert m["beta"] == pytest.approx(2.0, rel=0.05) and m["corr_benchmark"] > 0.99
    assert m["corr_portfolio"] < -0.95
    assert technical.risk_metrics(doble, 0.0)["beta"] is None            # sin índice no hay beta
    assert technical.beta_corr(doble[-20:], indice) == (None, None)       # muy pocas semanas en común


def _alta(db, ticker, precios, ccy="EUR", tipo="stock", ter=None):
    db.run("INSERT INTO instruments(ticker,name,currency,type,ter) VALUES(?,?,?,?,?)", (ticker, ticker, ccy, tipo, ter))
    for d, p in zip(_fechas(len(precios)), precios):
        db.run("INSERT INTO prices(ticker,date,close,currency,source) VALUES(?,?,?,?,'t')", (ticker, d, p, ccy))


def test_rentabilidad_total_en_eur_con_dividendos(empty_db):
    db = empty_db
    n = 200
    _alta(db, "DIV", [100.0] * n)
    fechas = _fechas(n)
    db.run("INSERT INTO dividends(ticker,date,amount,currency,source) VALUES('DIV',?,5,'EUR','t')", (fechas[100],))
    s = technical.eur_total_return("DIV")
    assert s["n_dividends"] == 1 and s["total_return"][-1][1] == pytest.approx(105.0) and s["prices"][-1][1] == 100.0
    assert technical.eur_total_return("DIV", dividends=False)["total_return"][-1][1] == pytest.approx(100.0)
    # en dólares: se convierte con el tipo del BCE de cada día (y sin tipos se avisa, no se inventa)
    _alta(db, "USD1", [50.0] * n, ccy="USD")
    assert technical.eur_total_return("USD1")["fx_ok"] is False
    for i, d in enumerate(fechas):
        db.run("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,'t')", (d, "USD", 1.0 + i / n))
    s = technical.eur_total_return("USD1")
    assert s["fx_ok"] and s["prices"][0][1] == pytest.approx(50.0) and s["prices"][-1][1] == pytest.approx(50 / (1 + (n - 1) / n))
    # peniques
    _alta(db, "PEN", [250.0] * n, ccy="GBp")
    for d in fechas:
        db.run("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,'t')", (d, "GBP", 0.5))
    assert technical.eur_total_return("PEN")["prices"][-1][1] == pytest.approx(5.0)


def _subida(n=800, r=0.0006, amp=0.004):
    return [100 * (1 + r) ** i * (1 + amp * math.sin(i)) for i in range(n)]


def test_etf_sin_datos_sec_puede_puntuar_a_largo_y_al_maximo(empty_db):
    db = empty_db
    _alta(db, "ETFX", _subida(), tipo="etf", ter=0.002)
    tech = technical.analyze("ETFX")
    rk = technical.asset_risk("ETFX")
    assert rk["available"] and rk["sharpe"] > 0.5 and rk["beta"] is None and rk["notes"]
    hs = technical.horizon_scores(tech, None, None, rk, {"type": "etf", "ter": 0.002})
    assert set(hs) == {"corto", "medio", "largo"}
    assert hs["medio"]["score"] == 10.0                      # la calidad SEC no aplicable ya no resta
    assert "Calidad fundamental ≥ 5/10" in hs["medio"]["na"]
    assert hs["largo"]["score"] == 10.0 and "Coste anual (TER) ≤ 0,30 %" in hs["largo"]["criteria"]
    assert "PER < 30" in hs["largo"]["na"]
    # sin métricas de riesgo ni fundamentales no hay base para una nota de largo plazo
    assert "largo" not in technical.horizon_scores(tech, None, None, None, {"type": "etf", "ter": None})
    # prob_loss = 0,0 y volatilidad 0,0 son datos válidos, no «dato ausente»
    ind = {**tech["indicators"], "vol_20d": 0.0}
    hz = {**tech["horizons"], "corto": {**tech["horizons"]["corto"], "prob_loss": 0.0}}
    h2 = technical.horizon_scores({**tech, "indicators": ind, "horizons": hz}, None, None, rk, None)
    assert "Volatilidad 20 sesiones < 35 %" in h2["corto"]["criteria"]
    assert "Históricamente < 45 % de meses en pérdidas" in h2["corto"]["criteria"]


def test_orden_por_puntuacion_y_rentabilidad_por_riesgo():
    a = {"score": 8.0, "return_per_risk": 0.2}
    b = {"score": 8.0, "return_per_risk": 0.9}
    c = {"score": 9.0, "return_per_risk": None}
    orden = sorted([a, b, c, None], key=technical.rank_key, reverse=True)
    assert orden == [c, b, a, None]


def test_distribucion_historica_incluye_ratio_y_ventanas_independientes():
    v = [100 * (1.0005 ** i) * (1 + 0.05 * math.sin(i / 9)) for i in range(900)]
    s = technical.forward_stats(v, 21)
    assert s["return_per_risk"] == pytest.approx(s["p50"] / abs(s["expected_shortfall_10"]))
    assert s["independent_windows"] == (len(v) - 1) // 21 and s["samples"] > 20 * s["independent_windows"]


# ------------------------------------------------------------------ simulación

def _sim(precios, pesos, divs=None, **kw):
    dias = sorted({d for s in precios.values() for d, _ in s})
    return technical.simulate_portfolio({k: finance.Series(v) for k, v in precios.items()}, divs or {}, pesos, dias, 10000.0, **kw), dias


def _dias(desde, n):
    d0 = date.fromisoformat(desde)
    return [(d0 + timedelta(days=i)).isoformat() for i in range(n)]


def test_simulacion_sin_costes_y_con_comisiones():
    dias = _dias("2024-03-01", 60)
    precios = {"A": [(d, 100.0) for d in dias], "B": [(d, 50.0) for d in dias]}
    r, _ = _sim(precios, {"A": 0.5, "B": 0.5})
    assert r["final"] == pytest.approx(10000) and r["fees_eur"] == 0 and r["trades"] == 2
    r, _ = _sim(precios, {"A": 0.5, "B": 0.5}, fees={"fixed_eur": 1.0, "pct": 0.001}, fx_assets={"B"})
    assert r["fees_eur"] == pytest.approx(2 + 10000 * 0.001, abs=0.05)
    assert r["final"] == pytest.approx(10000 - r["fees_eur"])
    r2, _ = _sim(precios, {"A": 0.5, "B": 0.5}, fees={"fixed_eur": 1.0, "fx_pct": 0.01}, fx_assets={"B"})
    # el cambio de divisa solo se cobra en el activo en divisa, sobre lo realmente invertido: c = 2 + 1 % × (10.000 − c) / 2
    assert r2["fees_eur"] == pytest.approx(52 / 1.005, abs=0.01)


def test_simulacion_dividendos_e_irpf():
    dias = _dias("2024-11-01", 120)                                     # cruza el cambio de año
    precios = {"A": [(d, 100.0) for d in dias]}
    divs = {"A": {dias[10]: 10.0}}                                      # 10 € por acción en 2024
    bruto, _ = _sim(precios, {"A": 1.0}, divs)
    assert bruto["final"] == pytest.approx(11000) and bruto["dividends_eur"] == pytest.approx(1000)
    neto, _ = _sim(precios, {"A": 1.0}, divs, taxes=True)
    assert neto["taxes_paid_eur"] == pytest.approx(190)                 # 19 % de 1.000 €, pagado al empezar 2025
    assert neto["final"] == pytest.approx(11000 - 190)
    assert neto["liquidation_tax_eur"] == pytest.approx(0, abs=1e-6)    # el precio no ha subido: no hay plusvalía latente


def test_simulacion_impuesto_al_liquidar_y_rebalanceo():
    dias = _dias("2024-03-01", 100)
    sube = [(d, 100.0 * (1 + i / 99)) for i, d in enumerate(dias)]      # dobla en el mismo año
    r, _ = _sim({"A": sube}, {"A": 1.0}, taxes=True)
    assert r["final"] == pytest.approx(20000)
    assert r["liquidation_tax_eur"] == pytest.approx(risk.spanish_savings_tax(10000))
    assert r["final_after_liquidation"] == pytest.approx(20000 - risk.spanish_savings_tax(10000))
    # rebalanceo anual: al cambiar de año vuelve a 50/50 y la plusvalía realizada tributa
    dias = _dias("2024-12-01", 60)
    a = [(d, 100.0 if d < "2024-12-20" else 200.0) for d in dias]
    b = [(d, 100.0) for d in dias]
    sin, _ = _sim({"A": a, "B": b}, {"A": 0.5, "B": 0.5}, rebalance="no", taxes=True)
    con, _ = _sim({"A": a, "B": b}, {"A": 0.5, "B": 0.5}, rebalance="anual", taxes=True)
    assert sin["final"] == pytest.approx(15000) and sin["trades"] == 2 and sin["taxes_paid_eur"] == 0
    assert con["trades"] == 4 and con["turnover_eur"] == pytest.approx(10000 + 2 * 2500)
    assert con["liquidation_tax_eur"] > 0 and con["final"] == pytest.approx(15000)   # el impuesto de 2025 aún no se ha pagado


def test_rentabilidades_anuales_encadenan_con_el_total():
    curva = [("2023-12-28", 100.0), ("2023-12-29", 104.0), ("2024-01-02", 101.0), ("2024-12-31", 120.0), ("2025-01-02", 126.0)]
    ys = technical.yearly_returns(curva, 100.0)
    assert [y["year"] for y in ys] == ["2023", "2024", "2025"]
    assert ys[1]["return"] == pytest.approx(120 / 104 - 1)              # incluye la caída de la primera sesión del año
    prod = 1.0
    for y in ys:
        prod *= 1 + y["return"]
    assert prod == pytest.approx(1.26)


def test_avisos_de_sobreajuste():
    base = {"years": 1.5, "max_drawdown": -0.05, "sharpe": 2.4, "cagr": 0.40, "weights": {"A": 0.7, "B": 0.3},
            "halves": [{"cagr": 0.9}, {"cagr": -0.1}], "cost_drag_cagr": 0.02,
            "benchmark": {"ticker": "IDX", "cagr": 0.5, "max_drawdown": -0.04}}
    txt = " ".join(w["text"] for w in technical.backtest_warnings(base))
    for clave in ("Sesgo de selección", "Sesgo de supervivencia", "Periodo corto", "caída superior al 15 %", "demasiado bueno",
                  "muy por encima", "concentrada", "inestable", "Comisiones e impuestos", "menos que el índice"):
        assert clave in txt, clave
    sobria = {"years": 10, "max_drawdown": -0.35, "sharpe": 0.5, "cagr": 0.06, "weights": {k: 0.2 for k in "ABCDE"},
              "halves": [{"cagr": 0.05}, {"cagr": 0.07}], "cost_drag_cagr": 0.002, "benchmark": {"ticker": "IDX", "cagr": 0.05, "max_drawdown": -0.3}}
    niveles = {w["level"] for w in technical.backtest_warnings(sobria)}
    assert "alta" not in niveles and len(technical.backtest_warnings(sobria)) == 2   # los dos sesgos se avisan siempre


def test_backtest_api_con_referencia_costes_e_impuestos(demo_client):
    c = demo_client
    b = c.post("/api/backtest", json={"weights": {"DEMO-ALFA": 1, "DEMO-BETA": 1}, "years": 3}).json()
    assert b["available"] and b["benchmark"]["ticker"] == "DEMO-MUNDO" and b["excess_cagr"] is not None
    assert b["costs"]["fees_eur"] > 0 and b["final_after_liquidation"] < b["final"] and b["gross"]["final"] >= b["final"]
    assert b["warnings"] and b["assumptions"] and "SIMULADO" in b["note"]
    prod = 1.0
    for y in b["yearly"]:
        prod *= 1 + y["return"]
    assert prod == pytest.approx(b["final"] / b["initial"])
    limpio = c.post("/api/backtest", json={"weights": {"DEMO-ALFA": 1, "DEMO-BETA": 1}, "years": 3, "costs": False, "taxes": False}).json()
    assert limpio["costs"]["fees_eur"] == 0 and limpio["costs"]["taxes_paid_eur"] == 0 and limpio["cost_drag_cagr"] == pytest.approx(0)
    assert limpio["final"] == pytest.approx(limpio["final_after_liquidation"]) and limpio["final"] > b["final"]
    caro = c.post("/api/backtest", json={"weights": {"DEMO-ALFA": 1, "DEMO-BETA": 1}, "years": 3, "fees": {"fixed_eur": 50}}).json()
    assert caro["costs"]["fees_eur"] > b["costs"]["fees_eur"] + 100
    assert c.post("/api/backtest", json={"weights": {"DEMO-ALFA": 1}, "fees": {"pct": "x"}}).status_code == 400


def test_backtest_api_indice_automatico_en_cualquier_grafia(demo_client):
    cuerpo = {"weights": {"DEMO-ALFA": 1, "DEMO-BETA": 1}, "years": 3}
    for valor in ("auto", "AUTO", "", None):
        b = demo_client.post("/api/backtest", json={**cuerpo, "benchmark": valor}).json()
        assert b["available"] and b["benchmark"] and b["benchmark"]["ticker"] == "DEMO-MUNDO", valor
    # un índice que no existe no se inventa: se simula sin comparación y se avisa
    b = demo_client.post("/api/backtest", json={**cuerpo, "benchmark": "NOEXISTE"}).json()
    assert b["available"] and b["benchmark"] is None and any("ndice de referencia" in w["text"] for w in b["warnings"])


def test_oportunidades_y_ficha_incluyen_metricas_de_riesgo(demo_client):
    c = demo_client
    d = c.get("/api/opportunities").json()
    assert d["benchmark"] == "DEMO-MUNDO" and "rate" in d["risk_free"]
    etf = next(x for x in d["items"] if x["type"] == "etf")
    assert etf["horizons"].get("largo") and etf["risk"]["sharpe"] is not None
    x = d["items"][0]
    assert {"sharpe", "sortino", "calmar", "max_drawdown", "beta", "corr_portfolio"} <= set(x["risk"])
    assert {"p10", "p50", "p90", "prob_loss", "return_per_risk"} <= set(x["risk_reward"]["medio"])
    t = c.get("/api/asset/DEMO-ALFA/technical").json()
    assert t["risk"]["available"] and t["scores"]["medio"]["score"] is not None and t["indicators"]["atr14"] > 0
