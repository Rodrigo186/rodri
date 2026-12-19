"""Correcciones pendientes: arrastre de pérdidas del IRPF, splits en posiciones, límites que bloquean órdenes
y contraseña para salir del modo solo lectura."""
from datetime import date

import pytest

from rim import finance, risk, state

PW = "ClaveDePrueba2026"
AHORA = date.today().year


# ------------------------------------------------------------------ 1. IRPF: pérdidas de años anteriores

def test_perdidas_se_arrastran_cuatro_anios_y_caducan():
    g = {2021: -1000.0, 2022: 600.0, 2026: 1000.0}
    a = risk.carry_forward(2022, g, {})
    assert a["base_eur"] == pytest.approx(0) and a["carry_used_eur"] == pytest.approx(600)
    assert a["pending"] == [{"year": 2021, "amount_eur": pytest.approx(400), "last_year": 2025}]
    # en 2026 la pérdida de 2021 ya no se puede compensar (2022-2025)
    b = risk.carry_forward(2026, g, {})
    assert b["base_eur"] == pytest.approx(1000) and b["expired_eur"] == pytest.approx(400) and b["pending_losses_eur"] == 0


def test_perdidas_anteriores_compensan_25_por_ciento_de_dividendos():
    # solo dividendos en el año: la pérdida pendiente compensa como mucho el 25 %
    r = risk.carry_forward(2025, {2024: -1000.0}, {2025: 1000.0})
    assert r["base_eur"] == pytest.approx(750) and r["carry_used_eur"] == pytest.approx(250)
    assert r["pending_losses_eur"] == pytest.approx(750)
    # el 25 % es un límite compartido con las pérdidas del propio año
    r2 = risk.carry_forward(2025, {2024: -1000.0, 2025: -100.0}, {2025: 1000.0})
    assert r2["offset_eur"] == pytest.approx(100) and r2["carry_used_eur"] == pytest.approx(150)
    assert r2["base_eur"] == pytest.approx(750)


def test_informe_fiscal_usa_perdidas_de_declaraciones_previas():
    realized = [{"date": "2026-05-01", "ticker": "A", "gain_eur": 2000.0, "buy_dates": ["2025-01-01"]}]
    rep = risk.tax_report(realized, 0, 2026, [], prior_losses={2024: 500.0})
    assert rep["taxable_base_eur"] == pytest.approx(1500) and rep["carry_used_eur"] == pytest.approx(500)
    assert rep["estimated_tax_eur"] == pytest.approx(1500 * 0.19)
    # sin pérdidas previas el resultado es el de siempre
    assert risk.tax_report(realized, 0, 2026, [])["taxable_base_eur"] == pytest.approx(2000)


def test_api_perdidas_anteriores(demo_client):
    c = demo_client
    ok = c.put("/api/tax/prior-losses", json={str(AHORA - 1): 300})
    assert ok.status_code == 200 and ok.json() == {str(AHORA - 1): 300.0}
    t = c.get("/api/tax").json()
    assert t["prior_losses_eur"] == {str(AHORA - 1): 300.0} and "pending_losses_by_year" in t
    for malo in ({str(AHORA): 10}, {str(AHORA - 6): 10}, {"abc": 1}, {str(AHORA - 1): -5}, {str(AHORA - 1): "x"}, {str(AHORA - 1): True}):
        assert c.put("/api/tax/prior-losses", json=malo).status_code == 400, malo
    assert c.put("/api/tax/prior-losses", json={}).json() == {}


# ------------------------------------------------------------------ 2. Splits en posiciones

def test_ajuste_por_split_de_operaciones_anteriores():
    txs = [{"id": 1, "date": "2024-01-10", "ticker": "x", "side": "buy", "quantity": 10, "price": 100.0},
           {"id": 2, "date": "2024-06-03", "ticker": "X", "side": "buy", "quantity": 5, "price": 30.0},
           {"id": 3, "date": "2024-01-10", "ticker": "Y", "side": "buy", "quantity": 1, "price": 50.0}]
    splits = [{"ticker": "X", "date": "2024-06-03", "ratio": 4.0}, {"ticker": "X", "date": "2099-01-01", "ratio": 10.0}]
    out, adj = finance.adjust_for_splits(txs, splits, "2026-01-01")
    assert out[0]["quantity"] == pytest.approx(40) and out[0]["price"] == pytest.approx(25)
    assert out[0]["quantity"] * out[0]["price"] == pytest.approx(1000)       # el importe no cambia
    assert out[1]["quantity"] == 5 and out[2]["quantity"] == 1                # el día del split y otros valores, igual
    assert adj == [{"ticker": "X", "date": "2024-06-03", "ratio": 4.0}]       # el split futuro no se aplica
    assert txs[0]["quantity"] == 10                                           # no modifica los registros originales


def test_split_en_cartera_de_demostracion(demo_client):
    from rim import db
    antes = {p["ticker"]: p for p in state.current()["positions"]}
    tk = "DEMO-ALFA"
    primera = db.q1("SELECT MIN(date) d FROM transactions WHERE ticker=?", (tk,))["d"][:10]
    db.run("INSERT INTO splits(ticker,date,ratio,source) VALUES(?,?,?,'t')", (tk, date.today().isoformat(), 2.0))
    state.invalidate()
    st = state.current()
    despues = {p["ticker"]: p for p in st["positions"]}
    assert primera < date.today().isoformat()
    assert despues[tk]["quantity"] == pytest.approx(antes[tk]["quantity"] * 2)
    assert despues[tk]["cost_eur"] == pytest.approx(antes[tk]["cost_eur"])
    assert st["summary"]["cash_eur"] == pytest.approx(state.current()["summary"]["cash_eur"])
    assert {"ticker": tk, "date": date.today().isoformat(), "ratio": 2.0} in st["summary"]["split_adjustments"]


# ------------------------------------------------------------------ 3. Límites de posición y sector

def test_limites_de_posicion_y_sector_bloquean_la_compra(demo_client):
    c = demo_client
    pv = c.post("/api/orders/preview", json={"ticker": "DEMO-MUNDO", "side": "buy", "quantity": 1}).json()
    assert any("pesaría" in e for e in pv["errors"])  # el ETF ya supera el 60 % en la demo
    assert c.post("/api/orders", json={"ticker": "DEMO-MUNDO", "side": "buy", "quantity": 1}).status_code == 400
    ok = c.post("/api/orders/preview", json={"ticker": "DEMO-BETA", "side": "buy", "quantity": 1}).json()
    assert not ok["errors"]
    lim0 = c.get("/api/settings").json()["risk_limits"]
    c.put("/api/risk/limits", json={"max_sector_pct": 0.001})
    pv = c.post("/api/orders/preview", json={"ticker": "DEMO-BETA", "side": "buy", "quantity": 1}).json()
    assert any("sector Utilities" in e for e in pv["errors"])
    # vender nunca se bloquea por estos límites
    sell = c.post("/api/orders/preview", json={"ticker": "DEMO-MUNDO", "side": "sell", "quantity": 1}).json()
    assert not sell["errors"]
    c.put("/api/risk/limits", json={"max_sector_pct": lim0["max_sector_pct"]})


# ------------------------------------------------------------------ 4. Solo lectura

def test_desactivar_solo_lectura_pide_contrasena(demo_client):
    c = demo_client
    assert c.post("/api/safety", json={"read_only": True}).json()["read_only"] is True
    assert c.post("/api/safety", json={"read_only": False}).status_code == 403
    assert c.post("/api/safety", json={"read_only": False, "password": "mala"}).status_code == 403
    assert c.get("/api/settings").json()["read_only"] is True
    assert c.post("/api/safety", json={"read_only": False, "password": PW}).json()["read_only"] is False
    # si ya está desactivado no hace falta contraseña
    assert c.post("/api/safety", json={"read_only": False}).status_code == 200
