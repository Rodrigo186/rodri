"""Pruebas de las correcciones de la revisión de código y de la auditoría de cálculos (diciembre de 2026)."""
from datetime import date, timedelta

import pytest

from rim import analysis, finance, orders, risk, state, technical
from rim.brokers import csv_import
from rim.data import news

HOY = date.today()


def _d(days: int) -> str:
    return (HOY + timedelta(days=days)).isoformat()


# ------------------------------------------------------------------ fechas

def test_fechas_futuras_o_imposibles_se_rechazan(demo_client):
    c = demo_client
    base = {"ticker": "DEMO-MUNDO", "side": "buy", "quantity": 1, "price": 1, "currency": "EUR"}
    assert c.post("/api/transactions", json={**base, "date": _d(1)}).status_code == 422
    assert c.post("/api/transactions", json={**base, "date": "2025-02-31"}).status_code == 422
    assert c.post("/api/cash", json={"date": _d(3), "type": "deposit", "amount_eur": 100}).status_code == 422
    assert c.post("/api/cash", json={"date": "2025-13-01", "type": "deposit", "amount_eur": 100}).status_code == 422
    assert c.post("/api/budget", json={"amount_eur": 100, "date": _d(1)}).status_code == 400
    assert c.post("/api/cash", json={"date": _d(0), "type": "deposit", "amount_eur": 100}).status_code == 200
    assert c.get("/api/dashboard").status_code == 200 and c.get("/api/history").status_code == 200


def test_historico_tolera_movimientos_con_fecha_futura_ya_guardados():
    cms = [{"date": _d(5), "type": "deposit", "amount_eur": 100, "id": 1}]
    assert finance.reconstruct_history([], cms, {}, {}, {}, _d(0)) == []
    cms.append({"date": "2025-02-31", "type": "deposit", "amount_eur": 50, "id": 2})
    cms.append({"date": _d(-2), "type": "deposit", "amount_eur": 70, "id": 3})
    h = finance.reconstruct_history([], cms, {}, {}, {}, _d(0))
    assert len(h) == 3 and h[-1]["total_eur"] == 70


def test_valid_date():
    assert finance.valid_date("2024-02-29") == "2024-02-29"
    for mala in ("2023-02-29", "24-01-01", "2024-1-1", _d(1), "1980-01-01", None, ""):
        with pytest.raises(ValueError):
            finance.valid_date(mala)
    assert finance.valid_date(_d(1), allow_future=True) == _d(1)


def test_ejecucion_de_orden_valida_fecha_y_cambio(demo_client):
    c = demo_client
    o = c.post("/api/orders", json={"ticker": "DEMO-MUNDO", "side": "buy", "quantity": 1, "rationale": "t"}).json()
    c.post(f"/api/orders/{o['id']}/approve", json={"password": "ClaveDePrueba2026", "phrase": f"APROBAR {o['id']}"})
    fill = {"fill_price": o["limit_price"], "fill_quantity": 1}
    assert c.post(f"/api/orders/{o['id']}/fill", json={**fill, "date": _d(2)}).status_code == 400
    assert c.post(f"/api/orders/{o['id']}/fill", json={**fill, "date": "2025-02-31"}).status_code == 400
    assert c.post(f"/api/orders/{o['id']}/fill", json={**fill, "fx_to_eur": -1}).status_code == 400
    assert c.post(f"/api/orders/{o['id']}/fill", json={**fill, "fx_to_eur": "abc"}).status_code == 400
    assert c.post(f"/api/orders/{o['id']}/fill", json={**fill, "fees_eur": -5}).status_code == 400
    assert c.post(f"/api/orders/{o['id']}/fill", json=fill).json()["status"] == "ejecutada"
    assert c.get("/api/dashboard").status_code == 200


# ------------------------------------------------------------------ IRPF

def test_irpf_perdidas_compensan_solo_el_25_por_ciento_de_los_dividendos():
    realized = [{"date": "2026-03-01", "ticker": "A", "gain_eur": -1000, "buy_dates": ["2025-01-01"]}]
    rep = risk.tax_report(realized, 1000, 2026, [])
    assert rep["taxable_base_eur"] == pytest.approx(750) and rep["loss_offset_eur"] == pytest.approx(250)
    assert rep["pending_losses_eur"] == pytest.approx(750)
    assert rep["estimated_tax_eur"] == pytest.approx(142.50)
    # pérdidas pequeñas: se compensan enteras
    assert risk.savings_base(-100, 1000) == {"base_eur": 900, "offset_eur": 100, "pending_losses_eur": 0}
    # sin pérdidas: suma simple; solo pérdidas: base cero y todo pendiente
    assert risk.savings_base(500, 300)["base_eur"] == 800
    assert risk.savings_base(-400, 0) == {"base_eur": 0, "offset_eur": 0, "pending_losses_eur": 400}
    # rendimientos negativos contra ganancias: mismo límite
    assert risk.savings_base(1000, -1000)["base_eur"] == pytest.approx(750)


def test_tramos_del_ahorro_por_ejercicio():
    assert risk.spanish_savings_tax(400_000, 2026) == pytest.approx(1140 + 9240 + 34500 + 27000 + 30000)
    assert risk.spanish_savings_tax(400_000, 2024) == pytest.approx(1140 + 9240 + 34500 + 27000 + 28000)
    assert risk.spanish_savings_tax(400_000, 2022) == pytest.approx(1140 + 9240 + 34500 + 200_000 * 0.26)
    assert risk.spanish_savings_tax(400_000) == risk.spanish_savings_tax(400_000, 2026)


def test_regla_de_los_dos_meses_de_fecha_a_fecha():
    def avisa(venta, recompra, ticker="A"):
        realized = [{"date": venta, "ticker": "A", "gain_eur": -100, "buy_dates": ["2023-01-01"]}]
        return bool(risk.tax_report(realized, 0, int(venta[:4]), [{"ticker": ticker, "side": "buy", "date": recompra}])
                    ["two_month_rule_warnings"])
    assert avisa("2025-07-01", "2025-09-01")        # 62 días, pero dentro de los dos meses
    assert not avisa("2025-12-31", "2026-03-01")    # fuera de plazo (28-feb era el último día)
    assert avisa("2025-12-31", "2026-02-28")
    assert avisa("2025-07-01", "2025-07-01")        # recompra el mismo día
    assert avisa("2025-07-01", "2025-05-01") and not avisa("2025-07-01", "2025-04-30")
    assert avisa("2025-07-01", "2025-07-10", ticker="a")
    assert risk._add_months(date(2025, 12, 31), 2) == date(2026, 2, 28)
    assert risk._add_months(date(2025, 1, 15), -2) == date(2024, 11, 15)


# ------------------------------------------------------------------ noticias

def test_ticker_de_noticias_distingue_mayusculas(empty_db):
    db = empty_db
    db.run("INSERT INTO instruments(ticker,name,currency) VALUES('SAN.MC','Banco Santander S.A.','EUR')")
    db.run("INSERT INTO instruments(ticker,name,currency) VALUES('NOW','ServiceNow Inc','USD')")
    db.run("INSERT INTO watchlist(ticker, added_at) VALUES('SAN.MC','2026-01-01')")
    db.run("INSERT INTO watchlist(ticker, added_at) VALUES('NOW','2026-01-01')")
    pats = news._entity_patterns()
    def tickers(title):
        return news.classify(title, "", "mercados", {"SAN.MC"}, {"NOW"}, pats)[1]
    assert tickers("Lawsuit filed in San Francisco against a retailer") == []
    assert tickers("What investors should do now") == []
    assert tickers("Banco Santander sube el dividendo") == ["SAN.MC"]
    assert tickers("BANCO SANTANDER gana un 10 % más") == ["SAN.MC"]
    assert tickers("SAN: resultados del tercer trimestre") == ["SAN.MC"]
    assert tickers("servicenow beats estimates; NOW shares jump") == ["NOW"]


# ------------------------------------------------------------------ riesgo

def _serie(db, ticker, precios, ccy="EUR"):
    db.run("INSERT OR IGNORE INTO instruments(ticker,name,currency,type) VALUES(?,?,?,'stock')", (ticker, ticker, ccy))
    n = len(precios)
    for i, p in enumerate(precios):
        db.run("INSERT INTO prices(ticker,date,close,currency,source) VALUES(?,?,?,?,'t')", (ticker, _d(i - n), p, ccy))
    db.run("INSERT INTO quotes(ticker,price,prev_close,currency,ts,source) VALUES(?,?,?,?,?,'t')",
           (ticker, precios[-1], precios[-1], ccy, _d(0)))


def _zigzag(n=120, amp=0.02, base=100.0):
    out, p = [], base
    for i in range(n):
        p *= 1 + (amp if i % 2 else -amp)
        out.append(p)
    return out


def test_volatilidad_de_cartera_renormaliza_y_avisa_si_falta_historico(empty_db):
    db = empty_db
    _serie(db, "AAA", _zigzag())
    db.run("INSERT INTO instruments(ticker,name,currency,type) VALUES('NUEVA','Nueva','EUR','stock')")
    db.run("INSERT INTO quotes(ticker,price,prev_close,currency,ts,source) VALUES('NUEVA',10,10,'EUR',?,'t')", (_d(0),))
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 30000)", (_d(-200),))
    q = db.q1("SELECT price FROM quotes WHERE ticker='AAA'")["price"]
    db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur) VALUES(?,?,?,?,?,?,1,0)",
           (_d(-100), "AAA", "buy", 100, q, "EUR"))
    state.invalidate()
    solo = risk.analyze(state.current())
    assert solo["volatility_coverage"] == pytest.approx(1.0)
    mv_a = 100 * q
    db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur) VALUES(?,?,?,?,?,?,1,0)",
           (_d(-1), "NUEVA", "buy", mv_a / 10, 10, "EUR"))
    state.invalidate()
    r = risk.analyze(state.current())
    # La posición sin histórico no puede reducir a la mitad la volatilidad publicada
    assert r["portfolio_volatility"] == pytest.approx(solo["portfolio_volatility"])
    assert r["volatility_coverage"] == pytest.approx(0.5, abs=0.01)
    assert any(f["kind"] == "datos" and "aproximación parcial" in f["message"] for f in r["findings"])


def test_volatilidad_incluye_el_riesgo_de_divisa(empty_db):
    db = empty_db
    _serie(db, "USDPLANO", [50.0] * 120, ccy="USD")       # precio plano en dólares
    fxs = _zigzag(140, amp=0.01, base=1.10)                # EUR/USD moviéndose
    for i, v in enumerate(fxs):
        db.run("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,'t')", (_d(i - 140 + 1), "USD", v))
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 10000)", (_d(-130),))
    db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur) VALUES(?,?,?,?,?,?,?,0)",
           (_d(-100), "USDPLANO", "buy", 10, 50, "USD", 0.9))
    state.invalidate()
    r = risk.analyze(state.current())
    assert r["volatility"]["USDPLANO"] > 0.10      # en dólares sería 0 %; en euros no
    assert r["portfolio_volatility"] > 0.10


# ------------------------------------------------------------------ splits

def test_valoracion_ajusta_splits_posteriores_al_informe(empty_db):
    db = empty_db
    db.run("INSERT INTO instruments(ticker,name,currency,type) VALUES('SPLT','Split Co','USD','stock')")
    db.run("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,'t')", (_d(-1), "USD", 1.0))
    db.run("INSERT INTO quotes(ticker,price,prev_close,currency,ts,source) VALUES('SPLT',100,100,'USD',?,'t')", (_d(0),))
    fin = (HOY - timedelta(days=200)).isoformat()
    filed = (HOY - timedelta(days=150)).isoformat()
    for metric, val, unit in (("revenue", 10_000.0, "USD"), ("net_income", 1_000.0, "USD"), ("shares_diluted", 100.0, "shares"),
                              ("eps_diluted", 10.0, "USD/shares"), ("dividends_per_share", 20.0, "USD/shares")):
        db.run("INSERT INTO fundamentals(ticker,metric,period_end,fy,fp,form,value,unit,source,filed) VALUES(?,?,?,?,?,?,?,?,?,?)",
               ("SPLT", metric, fin, 2026, "FY", "10-K", val, unit, "SEC EDGAR t", filed))
    antes = analysis.fundamentals("SPLT")["valuation"]
    assert antes["market_cap_fin"] == pytest.approx(10_000) and antes["pe"] == pytest.approx(10) and antes["split_factor"] == 1.0
    # split 10 por 1 posterior a la presentación del informe: el precio de hoy ya es post-split
    db.run("INSERT INTO splits(ticker,date,ratio,source) VALUES('SPLT',?,10,'t')", ((HOY - timedelta(days=30)).isoformat(),))
    f = analysis.fundamentals("SPLT")
    v = f["valuation"]
    assert v["split_factor"] == 10 and v["market_cap_fin"] == pytest.approx(100_000) and v["pe"] == pytest.approx(100)
    assert v["dividend_yield"] == pytest.approx(0.02)          # 20 $/acción antiguos = 2 $ de hoy sobre 100 $
    assert f["table"][-1]["eps_diluted"] == pytest.approx(1.0)
    # un split anterior a la presentación ya está recogido en el informe: no se aplica otra vez
    db.run("INSERT INTO splits(ticker,date,ratio,source) VALUES('SPLT',?,2,'t')", ((HOY - timedelta(days=180)).isoformat(),))
    assert analysis.fundamentals("SPLT")["valuation"]["split_factor"] == 10


# ------------------------------------------------------------------ CSV

def test_csv_numeros_con_punto_de_miles():
    n = csv_import._num
    assert n("1.000.000") == 1_000_000 and n("1,5") == 1.5 and n("120.50") == 120.5 and n("0.125") == 0.125
    assert n("1.234,56") == 1234.56 and n("1,234.56") == 1234.56
    with pytest.raises(ValueError):
        n("1.000")                                   # sin pistas: no se adivina
    assert n("1.000", "es") == 1000 and n("1.000", "en") == 1.0 and n("1,000", "en") == 1000
    assert csv_import.number_style(["1.000", "12,50"]) == "es"
    assert csv_import.number_style(["1.000", "120.50"]) == "en"
    assert csv_import.number_style(["1.000", "5"]) is None
    # fichero español: «1.000» es mil
    rows, errors = csv_import.parse("fecha;tipo;ticker;cantidad;precio;importe_eur\n"
                                    "02/01/2026;aportacion;;;;1.000\n05/01/2026;compra;VWCE;5;120,50;\n")
    assert not errors and rows[0]["amount_eur"] == 1000 and rows[1]["price"] == 120.5
    # fichero con punto decimal: «1.000» es uno
    rows, errors = csv_import.parse("fecha,tipo,ticker,cantidad,precio,importe_eur\n"
                                    "2026-01-02,aportacion,,,,1000\n2026-01-05,compra,VWCE,1.000,120.50,\n")
    assert not errors and rows[1]["quantity"] == 1.0
    # sin pistas: la fila se rechaza con un mensaje claro en la vista previa
    rows, errors = csv_import.parse("fecha;tipo;importe_eur\n02/01/2026;aportacion;1.000\n")
    assert not rows and "ambiguo" in errors[0]


def test_csv_fecha_futura_y_operaciones_identicas(empty_db):
    rows, errors = csv_import.parse(f"fecha,tipo,importe_eur\n{_d(2)},aportacion,100\n")
    assert not rows and "futura" in errors[0]
    txt = ("fecha,tipo,ticker,cantidad,precio,importe_eur\n2026-01-02,aportacion,,,,5000\n"
           "2026-01-05,compra,VWCE,5,120.50,\n2026-01-05,compra,VWCE,5,120.50,\n")
    rows, errors = csv_import.parse(txt)
    assert not errors and rows[1]["external_id"] != rows[2]["external_id"]
    assert csv_import.import_rows(rows) == {"added": 3, "duplicates": 0, "warnings": []}
    assert sum(l.qty for l in state.load_book().lots["VWCE"]) == 10
    # volver a importar el mismo fichero no duplica nada
    assert csv_import.import_rows(csv_import.parse(txt)[0])["duplicates"] == 3


# ------------------------------------------------------------------ auditoría de cálculos

def test_orden_en_peniques_registra_el_coste_correcto(empty_db):
    db = empty_db
    db.run("INSERT INTO instruments(ticker,name,currency,type) VALUES('LSE-X','Londres','GBp','stock')")
    db.run("INSERT INTO quotes(ticker,price,prev_close,currency,ts,source) VALUES('LSE-X',500,500,'GBp',?,'t')", (_d(0),))
    db.run("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,'t')", (_d(0), "GBP", 0.85))
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 6000)", (_d(-5),))
    state.invalidate()
    pv = orders.preview("LSE-X", "buy", 5)
    assert pv["currency"] == "GBp" and pv["limit_price"] == 500 and pv["gross_eur"] == pytest.approx(5 * 5 / 0.85)
    o = orders.create("LSE-X", "buy", 5, None, "prueba", "")
    assert o["currency"] == "GBp" and o["est_total_eur"] == pytest.approx(29.41, abs=0.01)
    o = orders.approve(o["id"], True, o["confirm_phrase"])
    orders.register_fill(o["id"], 500, 5, 1.0, None)
    st = state.current()
    pos = st["positions"][0]
    assert pos["cost_eur"] == pytest.approx(5 * 5 / 0.85 + 1.0)          # 30,41 €, no 2.942 €
    assert st["summary"]["cash_eur"] == pytest.approx(6000 - 5 * 5 / 0.85 - 1.0)
    assert abs(pos["pnl_pct"]) < 0.05


def test_norm_ccy_peniques_y_centimos():
    assert finance.norm_ccy("GBp", 250) == ("GBP", 2.5) and finance.norm_ccy("GBX", 250) == ("GBP", 2.5)
    assert finance.norm_ccy("GBx", 250) == ("GBP", 2.5) and finance.norm_ccy("gbx", 250) == ("GBP", 2.5)
    assert finance.norm_ccy("GBP", 250) == ("GBP", 250) and finance.norm_ccy("gbp", 250) == ("GBP", 250)
    assert finance.norm_ccy("ZAc", 100) == ("ZAR", 1.0) and finance.norm_ccy("ILA", 100) == ("ILS", 1.0)
    assert finance.minor_unit_divisor("GBp") == 100 and finance.minor_unit_divisor("USD") == 1


def test_minimo_de_efectivo_cuenta_las_compras_pendientes(empty_db):
    db = empty_db
    for tk in ("AAA", "BBB"):
        db.run("INSERT INTO instruments(ticker,name,currency,type) VALUES(?,?,'EUR','etf')", (tk, tk))
        db.run("INSERT INTO quotes(ticker,price,prev_close,currency,ts,source) VALUES(?,100,100,'EUR',?,'t')", (tk, _d(0)))
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 6000)", (_d(-5),))
    db.set_setting("risk_limits", {"min_cash_eur": 2000, "max_order_eur": 10000, "max_daily_orders_eur": 20000})
    state.invalidate()
    orders.create("AAA", "buy", 30, None, "t", "")          # 3.000 € + comisión pendientes
    pv = orders.preview("BBB", "buy", 25)                    # otros 2.500 €: quedarían ~498 €
    assert any("mínimo configurado" in e for e in pv["errors"])
    assert not orders.preview("BBB", "buy", 9)["errors"]


def test_rentabilidad_total_no_se_dispara_con_retiradas():
    cms = [{"date": "2025-01-01", "type": "deposit", "amount_eur": 10000, "id": 1},
           {"date": "2025-06-01", "type": "adjustment", "amount_eur": 2000, "id": 2},
           {"date": "2025-07-01", "type": "withdrawal", "amount_eur": 9000, "id": 3}]
    s = finance.summary(finance.build_book([], cms), [])
    assert s["total_pnl_eur"] == pytest.approx(2000) and s["total_return_pct"] == pytest.approx(0.20)
    cms[2]["amount_eur"] = 10000
    assert finance.summary(finance.build_book([], cms), [])["total_return_pct"] == pytest.approx(0.20)


def test_twr_retirada_primer_dia_y_flujos_sin_punto():
    h = [{"date": "2025-01-01", "total_eur": 1000}, {"date": "2025-01-02", "total_eur": 1100},
         {"date": "2025-01-03", "total_eur": 500}]
    assert finance.twr(h, {"2025-01-01": 1000, "2025-01-03": -600}) == pytest.approx(0.10)
    # primer día: aportación de 10.000 y compras con comisión dejan 9.996 al cierre
    h = [{"date": "2025-01-01", "total_eur": 9996}, {"date": "2025-01-02", "total_eur": 9996}]
    assert finance.twr(h, {"2025-01-01": 10000}) == pytest.approx(-0.0004)
    # con fecha de inicio posterior, el primer punto es solo la base
    h = [{"date": "2025-01-01", "total_eur": 1000}, {"date": "2025-01-05", "total_eur": 2000}]
    assert finance.twr(h, {"2025-01-01": 1000, "2025-01-03": 1000}) == pytest.approx(0.0)


def test_mes_en_curso_incluye_la_primera_sesion():
    primero = HOY.replace(day=1)
    fin_anterior = primero - timedelta(days=1)
    h = [{"date": (fin_anterior - timedelta(days=1)).isoformat(), "total_eur": 1000.0},
         {"date": fin_anterior.isoformat(), "total_eur": 1000.0}, {"date": primero.isoformat(), "total_eur": 1100.0}]
    if HOY > primero:
        h.append({"date": HOY.isoformat(), "total_eur": 1210.0})
    esperado = h[-1]["total_eur"] / 1000.0 - 1
    r = finance.period_returns(h, {h[0]["date"]: 1000.0}, HOY.isoformat())
    assert r["mtd"] == pytest.approx(esperado)


def test_plusvalia_estimada_de_venta_por_fifo(empty_db):
    db = empty_db
    db.run("INSERT INTO instruments(ticker,name,currency,type) VALUES('AAA','A','EUR','stock')")
    db.run("INSERT INTO quotes(ticker,price,prev_close,currency,ts,source) VALUES('AAA',200,200,'EUR',?,'t')", (_d(0),))
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 5000)", (_d(-50),))
    for dd, px in ((-40, 100), (-20, 200)):
        db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur) VALUES(?,?,?,?,?,?,1,0)",
               (_d(dd), "AAA", "buy", 10, px, "EUR"))
    state.invalidate()
    from rim import agents
    pos = state.current()["positions"][0]
    assert agents.fifo_sale_gain("AAA", 10, pos) == pytest.approx(1000)     # con coste medio saldrían 500
    assert agents.fifo_sale_gain("AAA", 20, pos) == pytest.approx(1000)


def test_rsi_plano_y_bollinger_poblacional(empty_db):
    assert technical.rsi([100.0] * 40)[-1] == 50.0
    assert technical.rsi([100.0 + i for i in range(40)])[-1] == 100.0
    v = [100 + (i % 7) * 1.5 + i * 0.1 for i in range(120)]
    _serie(empty_db, "BOL", v)
    ind = technical.analyze("BOL")["indicators"]
    ult = v[-20:]
    media = sum(ult) / 20
    sd_pob = (sum((x - media) ** 2 for x in ult) / 20) ** 0.5
    assert ind["bb_upper"] == pytest.approx(media + 2 * sd_pob) and ind["bb_lower"] == pytest.approx(media - 2 * sd_pob)
