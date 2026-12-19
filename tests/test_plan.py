"""Tamaño de posición, salidas y cartera núcleo + satélite (Fase 3, puntos 9 y 10)."""
import math
from datetime import date, timedelta

import pytest

from rim import coresat, risk, sizing, state

HOY = date.today()


def _d(n):
    return (HOY + timedelta(days=n)).isoformat()


def _alta(db, ticker, precios, tipo="stock", sector=None, ccy="EUR", ter=None):
    db.run("INSERT INTO instruments(ticker,name,currency,type,sector,ter) VALUES(?,?,?,?,?,?)",
           (ticker, ticker, ccy, tipo, sector, ter))
    n = len(precios)
    for i, p in enumerate(precios):
        db.run("INSERT INTO prices(ticker,date,close,currency,source) VALUES(?,?,?,?,'t')", (ticker, _d(i - n + 1), p, ccy))
    db.run("INSERT INTO quotes(ticker,price,prev_close,currency,ts,source) VALUES(?,?,?,?,?,'t')",
           (ticker, precios[-1], precios[-2], ccy, _d(0)))


def _compra(db, ticker, qty, precio, dias=-100, ccy="EUR", fx=1.0):
    db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur) VALUES(?,?,'buy',?,?,?,?,0)",
           (_d(dias), ticker, qty, precio, ccy, fx))


def _onda(n=400, base=100.0, amp=0.01, deriva=0.0):
    return [base * (1 + deriva) ** i * (1 + amp * math.sin(i * 0.9)) for i in range(n)]


@pytest.fixture()
def cartera(empty_db):
    """100 000 €: 60 000 en un ETF global (núcleo), 10 000 en una acción (satélite) y 30 000 en efectivo."""
    db = empty_db
    _alta(db, "MUNDO", [100.0] * 400, tipo="etf", sector="Diversificado", ter=0.002)
    _alta(db, "IDEA", _onda(), tipo="stock", sector="Tecnología")
    _alta(db, "NUEVA", _onda(base=50.0), tipo="stock", sector="Salud")
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 100000)", (_d(-200),))
    _compra(db, "MUNDO", 600, 100.0)
    precio_idea = db.q1("SELECT price FROM quotes WHERE ticker='IDEA'")["price"]
    _compra(db, "IDEA", 10000 / precio_idea, precio_idea)
    return db


def _estado():
    return coresat.status(state.current(), state.instruments())


def test_limite_satelite_segun_tolerancia_y_fijado_por_el_titular(empty_db):
    db = empty_db
    assert coresat.policy()["max_satellite_pct"] == 0.20 and coresat.policy()["tolerance"] == "media"
    db.set_setting("profile", {"risk_tolerance": "baja"})
    assert coresat.policy()["max_satellite_pct"] == 0.10
    db.set_setting("profile", {"risk_tolerance": "alta"})
    assert coresat.policy()["max_satellite_pct"] == 0.30
    db.set_setting("risk_limits", {"max_satellite_pct": 0.15})
    p = coresat.policy()
    assert p["max_satellite_pct"] == 0.15 and "fijado por ti" in p["source"]
    assert risk.limits()["max_satellite_pct"] == 0.15          # los límites de Riesgos usan la misma política


def test_clasificacion_nucleo_o_satelite(empty_db):
    db = empty_db
    assert coresat.bucket({"ticker": "A", "type": "etf", "sector": "Diversificado"}) == "nucleo"
    assert coresat.bucket({"ticker": "B", "type": "etf", "sector": "Renta fija"}) == "nucleo"
    assert coresat.bucket({"ticker": "C", "type": "etf", "sector": "Tecnología"}) == "satelite"   # ETF sectorial
    assert coresat.bucket({"ticker": "D", "type": "stock", "sector": "Diversificado"}) == "satelite"
    assert coresat.bucket(None) == "satelite"
    db.set_setting("core_overrides", {"C": "nucleo"})
    assert coresat.bucket({"ticker": "c", "type": "etf", "sector": "Tecnología"}) == "nucleo"


def test_reparto_y_alertas_de_concentracion(cartera):
    db = cartera
    cs = _estado()
    assert cs["core_pct"] == pytest.approx(0.60) and cs["satellite_pct"] == pytest.approx(0.10)
    assert cs["cash_pct"] == pytest.approx(0.30)
    assert cs["satellite_room_eur"] == pytest.approx(10000) and cs["satellite_position_max_eur"] == pytest.approx(5000)
    # IDEA pesa el 10 % y el tope por idea es el 5 %: alerta media, pero el satélite total (10 %) cabe en el 20 %
    assert [(b["level"], b["ticker"]) for b in cs["breaches"]] == [("media", "IDEA")]
    assert cs["within_limits"] is False
    # perfil prudente: el satélite pasa a estar en el límite (10 %) y no salta la alerta alta; con el 8 % sí
    db.set_setting("risk_limits", {"max_satellite_pct": 0.08})
    cs = _estado()
    alta = [b for b in cs["breaches"] if b["level"] == "alta"]
    assert len(alta) == 1 and "8 %" in alta[0]["message"] and cs["satellite_room_eur"] == 0.0
    # las alertas llegan al análisis de riesgos de la cartera
    r = risk.analyze(state.current())
    assert any(f.get("kind") == "nucleo-satelite" and f["level"] == "alta" for f in r["findings"])
    assert r["core_satellite"]["satellite_pct"] == pytest.approx(0.10)


def test_alerta_sin_nucleo_y_nucleo_caro(empty_db):
    db = empty_db
    _alta(db, "CARO", [100.0] * 300, tipo="etf", sector="Global", ter=0.0075)
    _alta(db, "SOLA", _onda(300), tipo="stock")
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 10000)", (_d(-200),))
    _compra(db, "SOLA", 3, db.q1("SELECT price FROM quotes WHERE ticker='SOLA'")["price"])
    cs = _estado()
    assert any("No tienes núcleo" in b["message"] for b in cs["breaches"])
    _compra(db, "CARO", 50, 100.0)
    cs = _estado()
    assert not any("No tienes núcleo" in b["message"] for b in cs["breaches"])
    caro = [b for b in cs["breaches"] if b["ticker"] == "CARO"]
    assert len(caro) == 1 and caro[0]["level"] == "baja" and "0,75 %" in caro[0]["message"]


def test_nucleo_propuesto_reparte_el_minimo_y_excluye_acciones(empty_db):
    plan = coresat.core_plan({"model": "agresiva"}, 50000)
    assert plan["model"] == "agresiva" and plan["satellite_max_pct"] == 0.20 and plan["core_min_pct"] == pytest.approx(0.80)
    assert all(l["class"] != "rv_satelite" for l in plan["lines"])
    assert sum(l["weight_in_core"] for l in plan["lines"]) == pytest.approx(1.0)
    assert sum(l["amount_min_eur"] for l in plan["lines"]) == pytest.approx(40000)
    assert 0 < plan["weighted_ter"] <= 0.003 and all(l["vehicle"]["isin"] for l in plan["lines"])


def test_stop_dentro_de_los_margenes_de_cada_horizonte():
    # el ATR daría un stop del 0,5 % (demasiado cerca): se usa el mínimo del horizonte
    s = sizing.stop_level(100.0, {"atr14": 0.2}, "corto")
    assert s["stop_pct"] == pytest.approx(0.04) and "margen del horizonte" in s["method"]
    # ATR enorme: se limita al máximo
    assert sizing.stop_level(100.0, {"atr14": 20.0}, "corto")["stop_pct"] == pytest.approx(0.10)
    # dentro del margen manda el nivel más cercano al precio: 2,5 × ATR = 6 % frente al soporte al 8,9 %
    s = sizing.stop_level(100.0, {"atr14": 2.4, "support_60d": 92.0}, "corto")
    assert s["stop"] == pytest.approx(94.0) and "rango medio diario" in s["method"]
    s = sizing.stop_level(100.0, {"atr14": 3.6, "support_60d": 95.0}, "corto")     # ATR 9 %, soporte 5,95 %
    assert s["stop"] == pytest.approx(95.0 * 0.99) and "soporte" in s["method"]
    # medio plazo: media de 200 sesiones
    s = sizing.stop_level(100.0, {"sma200": 92.0}, "medio")
    assert s["stop"] == pytest.approx(92.0 * 0.97) and "200 sesiones" in s["method"]
    # sin indicadores no se inventa un nivel técnico: se usa el mínimo del horizonte y se dice
    assert sizing.stop_level(50.0, {}, "largo")["stop_pct"] == pytest.approx(0.15)


def test_tamano_por_riesgo_y_recorte_por_limites(cartera):
    db = cartera
    plan = sizing.position_plan("nueva")
    assert plan["available"] and plan["bucket"] == "satelite" and set(plan["plans"]) == {"corto", "medio", "largo"}
    assert "PROPUESTA" in plan["disclaimer"] and plan["exit"] is None and plan["held"] is False
    p = plan["plans"]["corto"]
    total = 100000.0
    caps = {c["name"]: c["amount_eur"] for c in p["caps"]}
    # riesgo fijo: 1 % del patrimonio ÷ distancia al stop
    assert p["risk_budget_eur"] == pytest.approx(total * 0.01)
    assert caps["riesgo por operación"] == pytest.approx(1000 / p["stop_pct"])
    assert caps["tope por idea satélite"] == pytest.approx(5000) and caps["margen de la parte satélite"] == pytest.approx(10000)
    # manda el tope más pequeño, y las acciones se redondean hacia abajo
    menor = min(p["caps"], key=lambda c: c["amount_eur"])
    assert menor["binding"] and p["binding"] == menor["name"]
    assert p["shares"] == math.floor(menor["amount_eur"] / p["entry"] + 1e-9) and p["amount_eur"] <= menor["amount_eur"] + 1e-6
    assert p["weight_after"] <= 0.05 + 1e-9
    # si salta el stop, la pérdida no supera el riesgo presupuestado (más comisión)
    assert p["loss_if_stop_eur"] <= p["risk_budget_eur"] + p["est_fees_eur"] + 1e-6
    # objetivo = 2 veces lo arriesgado; a medio 2,5 y a largo 3
    assert p["target"] == pytest.approx(p["entry"] + 2.0 * (p["entry"] - p["stop"]))
    m = plan["plans"]["medio"]
    assert m["target"] == pytest.approx(m["entry"] + 2.5 * (m["entry"] - m["stop"])) and m["stop_pct"] >= 0.07
    assert plan["plans"]["largo"]["timeout_days"] is None and len(p["exit_rules"]) == 5
    # tolerancia baja: se arriesga la mitad
    db.set_setting("profile", {"risk_tolerance": "baja"})
    assert sizing.position_plan("NUEVA")["plans"]["corto"]["risk_budget_eur"] == pytest.approx(total * 0.005)
    # satélite lleno: no cabe nada y se explica por qué
    db.set_setting("risk_limits", {"max_satellite_pct": 0.05})
    lleno = sizing.position_plan("NUEVA")["plans"]["corto"]
    assert lleno["shares"] == 0 and lleno["binding"] == "margen de la parte satélite" and "no cabe" in lleno["notes"][0]


def test_tope_reducido_para_activos_muy_volatiles(cartera):
    db = cartera
    _alta(db, "LOCA", _onda(amp=0.06), tipo="stock")           # oscila ±6 %: volatilidad anual muy superior al 20 %
    db.set_setting("risk_limits", {"max_satellite_position_pct": 0.5, "max_position_pct": 0.10, "max_order_eur": 1e6})
    p = sizing.position_plan("LOCA")["plans"]["largo"]
    cap = next(c for c in p["caps"] if c["name"] == "tope por posición")
    assert cap["amount_eur"] < 0.10 * 100000 * 0.5 and "reducido" in cap["why"]


def test_sin_patrimonio_o_sin_datos_no_se_propone_nada(empty_db):
    db = empty_db
    _alta(db, "SOLO", _onda(300))
    r = sizing.position_plan("SOLO")
    assert r["available"] is False and "presupuesto" in r["reason"]
    assert sizing.position_plan("NOEXISTE")["available"] is False


def test_nucleo_sin_stop_y_con_peso_objetivo(cartera):
    db = cartera
    _alta(db, "VWCE", [120.0] * 400, tipo="etf", sector="Global", ter=0.0019)
    db.set_setting("profile", {"model": "equilibrada", "monthly_eur": 400})
    plan = sizing.position_plan("VWCE")
    assert plan["bucket"] == "nucleo" and list(plan["plans"]) == ["largo"]
    p = plan["plans"]["largo"]
    assert p["stop"] is None and p["target"] is None and p["in_model"] and "Sin stop" in p["exit_rules"][0]
    # equilibrada: 50 % del núcleo en renta variable global; núcleo mínimo 80 % → 40 000 € de 100 000 €
    objetivo = next(c for c in p["caps"] if c["name"] == "peso objetivo en el núcleo")
    assert objetivo["amount_eur"] == pytest.approx(40000)
    assert p["monthly_eur"] == pytest.approx(200)
    # manda el menor: el efectivo disponible o el límite por orden, nunca más que el objetivo
    assert p["amount_eur"] <= min(c["amount_eur"] for c in p["caps"]) + 1e-6 and p["shares"] > 0
    # la posición del núcleo que ya tienes se revisa sin stops
    ex = sizing.position_plan("MUNDO")["exit"]["largo"]
    assert ex["verdict"] == "mantener" and ex["trailing_stop"] is None


def _posicion(db, ticker, precio_compra, precios, dias=-30):
    _alta(db, ticker, precios, tipo="stock")
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 50000)", (_d(-300),))
    _compra(db, ticker, 10, precio_compra, dias=dias)


def test_revision_de_salida_stop_objetivo_y_tiempo(empty_db):
    db = empty_db
    plano = [100.0 + 0.3 * math.sin(i) for i in range(300)]
    # 1) cae un 12 % desde el precio medio: supera el stop inicial de corto plazo (máx. 10 %)
    _posicion(db, "PIERDE", 100.0, plano[:-1] + [88.0])
    ex = sizing.position_plan("PIERDE")["exit"]
    assert ex["corto"]["verdict"] == "valorar venta" and ex["corto"]["pnl_pct"] == pytest.approx(-0.12)
    assert "stop inicial" in ex["corto"]["reasons"][0]["text"] and "dos meses" in ex["corto"]["tax_note"]
    assert ex["largo"]["verdict"] != "valorar venta" or ex["largo"]["pnl_pct"] <= -0.15    # a largo el margen es mayor
    # 2) gana un 30 %: objetivo de corto alcanzado → revisar, no vender por sistema
    _alta(db, "GANA", plano[:-1] + [130.0])
    _compra(db, "GANA", 10, 100.0, dias=-30)
    ex = sizing.position_plan("GANA")["exit"]["corto"]
    assert ex["verdict"] == "revisar" and any("objetivo" in r["text"] for r in ex["reasons"])
    # 3) lleva 200 días sin moverse: se pasa del horizonte de corto plazo (90 días)
    _alta(db, "QUIETA", plano)
    _compra(db, "QUIETA", 10, 100.0, dias=-200)
    ex = sizing.position_plan("QUIETA")["exit"]
    assert ex["corto"]["verdict"] == "revisar" and any("200 días" in r["text"] for r in ex["corto"]["reasons"])
    assert ex["corto"]["days_held"] == 200
    # 4) recién comprada y sin cambios: ninguna regla activada
    _alta(db, "BIEN", [100.0 + 0.01 * i for i in range(300)])
    _compra(db, "BIEN", 10, 102.9, dias=-5)
    ex = sizing.position_plan("BIEN")["exit"]["corto"]
    assert ex["verdict"] == "mantener" and "Ninguna regla" in ex["reasons"][0]["text"]


def test_precio_medio_en_peniques_no_dispara_un_stop_falso(empty_db):
    db = empty_db
    db.run("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,'t')", (_d(-1), "GBP", 0.85))
    _alta(db, "LON", [500.0 + math.sin(i) for i in range(300)], ccy="GBp")
    db.run("INSERT INTO cash_movements(date,type,amount_eur) VALUES(?, 'deposit', 50000)", (_d(-300),))
    _compra(db, "LON", 100, 500.0, dias=-20, ccy="GBp", fx=1 / 0.85)
    plan = sizing.position_plan("LON")
    ex = plan["exit"]["corto"]
    assert abs(ex["pnl_pct"]) < 0.01 and ex["verdict"] == "mantener"
    p = plan["plans"]["corto"]
    assert p["currency"] == "GBp" and 450 < p["stop"] < 500                    # stop en peniques, como cotiza
    if p["shares"]:
        assert p["amount_eur"] == pytest.approx(p["shares"] * p["entry"] / 100 / 0.85)


def test_api_plan_nucleo_satelite_y_limites(demo_client):
    c = demo_client
    antes = c.get("/api/orders").json()["orders"]
    plan = c.get("/api/asset/DEMO-ALFA/plan").json()
    assert plan["available"] and plan["bucket"] == "satelite" and "PROPUESTA" in plan["disclaimer"]
    assert plan["exit"]["corto"]["verdict"] in ("mantener", "revisar", "valorar venta")
    nucleo = c.get("/api/asset/DEMO-MUNDO/plan").json()
    assert nucleo["bucket"] == "nucleo" and nucleo["plans"]["largo"]["stop"] is None
    cs = c.get("/api/core-satellite").json()
    assert cs["core_pct"] + cs["satellite_pct"] + cs["cash_pct"] == pytest.approx(1.0, abs=0.01)
    assert cs["plan"]["lines"] and cs["policy"]["max_satellite_pct"] == 0.20
    # las alertas del reparto aparecen en Riesgos
    r = c.get("/api/risk").json()
    assert r["core_satellite"]["satellite_pct"] == pytest.approx(cs["satellite_pct"])
    assert len([f for f in r["findings"] if f.get("kind") == "nucleo-satelite"]) == len(cs["breaches"])
    # y el agente de riesgos las convierte en alertas del panel
    c.post("/api/agents/riesgos/run")
    avisos = c.get("/api/alerts").json()
    avisos = avisos.get("alerts", avisos) if isinstance(avisos, dict) else avisos
    assert any(a.get("kind") == "nucleo-satelite" and a.get("level") == "alta" for a in avisos)
    # el titular puede fijar su propio límite; los valores absurdos se rechazan
    lim = c.get("/api/risk").json()["limits"]
    assert c.put("/api/risk/limits", json={**lim, "max_satellite_pct": 0.5}).status_code == 200
    assert c.get("/api/core-satellite").json()["policy"]["max_satellite_pct"] == 0.5
    assert c.put("/api/risk/limits", json={**lim, "max_satellite_pct": 5}).status_code == 400
    assert c.put("/api/risk/limits", json={**lim, "max_satellite_pct": True}).status_code == 400
    # nada de esto crea órdenes
    assert c.get("/api/orders").json()["orders"] == antes


def test_plan_respeta_el_limite_por_sector(cartera):
    from rim import orders
    db = cartera
    _alta(db, "OTRA", _onda(base=40.0), tipo="stock", sector="Tecnología")   # mismo sector que IDEA (10 % del patrimonio)
    db.set_setting("risk_limits", {"max_sector_pct": 0.12})
    for hz, p in sizing.position_plan("OTRA")["plans"].items():
        caps = {c["name"]: c for c in p["caps"]}
        assert "tope por sector" in caps and "Tecnología" in caps["tope por sector"]["why"]
        assert caps["tope por sector"]["amount_eur"] < 2000 and p["binding"] == "tope por sector", hz
        assert p["shares"] > 0 and 10000 + p["amount_eur"] <= 0.12 * 100000
        # la orden con esa cantidad pasa el control de sector
        pv = orders.preview("OTRA", "buy", p["shares"])
        assert not [e for e in pv["errors"] if "sector" in e], pv["errors"]
        # y con una acción más ya no
        if p["binding"] == "tope por sector":
            assert any("sector" in e for e in orders.preview("OTRA", "buy", p["shares"] + 1)["errors"])
    # sector ya lleno: no cabe nada
    db.set_setting("risk_limits", {"max_sector_pct": 0.08})
    lleno = sizing.position_plan("OTRA")["plans"]["corto"]
    assert lleno["shares"] == 0 and lleno["binding"] == "tope por sector"
    # los ETF y las acciones de otro sector no tienen este tope; las acciones sin sector avisan
    assert "tope por sector" not in {c["name"] for c in sizing.position_plan("MUNDO")["plans"]["largo"]["caps"]}
    _alta(db, "SINSECTOR", _onda(base=30.0), tipo="stock")
    assert any("sector asignado" in n for n in sizing.position_plan("SINSECTOR")["plans"]["corto"]["notes"])
