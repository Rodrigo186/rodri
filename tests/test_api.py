"""Pruebas de integración de la API en modo demostración (datos ficticios, sin red)."""
import pytest

PW = "ClaveDePrueba2026"


def test_all_get_endpoints(demo_client):
    c = demo_client
    for path in ["/api/dashboard", "/api/portfolio", "/api/history", "/api/asset/DEMO-ALFA", "/api/asset/DEMO-ALFA/chart?period=5y",
                 "/api/news", "/api/news?category=mis-inversiones", "/api/opportunities", "/api/strategy", "/api/risk", "/api/tax",
                 "/api/rebalance", "/api/orders", "/api/agents", "/api/settings", "/api/system/diagnostics", "/api/audit",
                 "/api/macro", "/api/chat", "/api/reports", "/api/transactions", "/api/instruments", "/api/alerts",
                 "/api/research", "/api/system/backups", "/api/export", "/api/import/template", "/"]:
        r = c.get(path)
        assert r.status_code == 200, (path, r.text[:200])


def test_dashboard_identities(demo_client):
    s = demo_client.get("/api/dashboard").json()["summary"]
    assert s["total_eur"] == pytest.approx(s["market_value_eur"] + s["cash_eur"])
    assert s["unrealized_pnl_eur"] == pytest.approx(s["market_value_eur"] - s["cost_eur"])
    assert s["total_pnl_eur"] == pytest.approx(s["total_eur"] - s["contributed_eur"])
    assert s["complete"]


def test_auth_required_and_csrf_and_host(demo_client):
    c = demo_client
    from fastapi.testclient import TestClient
    from rim.main import app
    anon = TestClient(app)
    assert anon.get("/api/dashboard").status_code == 401
    tok = c.headers.pop("x-csrf-token")
    assert c.post("/api/sync", json={}).status_code == 403
    c.headers["x-csrf-token"] = tok
    assert c.get("/api/dashboard", headers={"host": "atacante.example"}).status_code == 403
    assert c.post("/api/auth/setup", json={"username": "otro", "password": "OtraClave20261"}).status_code == 409


def test_login_lockout(demo_client):
    from fastapi.testclient import TestClient
    from rim.main import app
    anon = TestClient(app)
    for _ in range(5):
        assert anon.post("/api/auth/login", json={"username": "titular", "password": "mala"}).status_code == 401
    assert anon.post("/api/auth/login", json={"username": "titular", "password": PW}).status_code == 429


def test_order_lifecycle_and_safeguards(demo_client):
    c = demo_client
    cash0 = c.get("/api/dashboard").json()["summary"]["cash_eur"]
    pv = c.post("/api/orders/preview", json={"ticker": "DEMO-BETA", "side": "buy", "quantity": 3}).json()
    assert not pv["errors"] and pv["cash_after_eur"] == pytest.approx(cash0 - pv["gross_eur"] - pv["fees_eur"])
    o = c.post("/api/orders", json={"ticker": "DEMO-BETA", "side": "buy", "quantity": 3, "rationale": "test"}).json()
    assert o["status"] == "pendiente"
    # duplicado
    assert c.post("/api/orders", json={"ticker": "DEMO-BETA", "side": "buy", "quantity": 1}).status_code == 400
    # importe superior al efectivo (sin apalancamiento)
    r = c.post("/api/orders", json={"ticker": "DEMO-ALFA", "side": "buy", "quantity": 10 ** 6})
    assert r.status_code == 400 and "efectivo" in r.json()["detail"]
    # venta en corto
    r = c.post("/api/orders", json={"ticker": "DEMO-GAMA", "side": "sell", "quantity": 10 ** 4})
    assert r.status_code == 400
    # no se puede registrar ejecución sin aprobar
    assert c.post(f"/api/orders/{o['id']}/fill", json={"fill_price": 1, "fill_quantity": 1}).status_code == 400
    # aprobación: contraseña y frase
    assert c.post(f"/api/orders/{o['id']}/approve", json={"password": "x", "phrase": f"APROBAR {o['id']}"}).status_code == 400
    assert c.post(f"/api/orders/{o['id']}/approve", json={"password": PW, "phrase": "si"}).status_code == 400
    a = c.post(f"/api/orders/{o['id']}/approve", json={"password": PW, "phrase": f"APROBAR {o['id']}"}).json()
    assert a["status"] == "aprobada_manual"  # nunca se marca como ejecutada sin registrar la ejecución real
    assert c.post(f"/api/orders/{o['id']}/approve", json={"password": PW, "phrase": f"APROBAR {o['id']}"}).status_code == 400
    # no se puede registrar más cantidad de la aprobada
    assert c.post(f"/api/orders/{o['id']}/fill", json={"fill_price": a["limit_price"], "fill_quantity": 4}).status_code == 400
    f = c.post(f"/api/orders/{o['id']}/fill", json={"fill_price": a["limit_price"], "fill_quantity": 3, "fees_eur": 1}).json()
    assert f["status"] == "ejecutada"
    s = c.get("/api/dashboard").json()["summary"]
    assert s["cash_eur"] == pytest.approx(cash0 - 3 * a["limit_price"] - 1)
    tx = [t for t in c.get("/api/transactions").json()["transactions"] if t["order_id"] == o["id"]]
    assert len(tx) == 1
    audit = c.get("/api/audit").json()
    assert audit["chain"]["ok"] and any(e["action"] == "orden.aprobada_manual" for e in audit["entries"])


def test_read_only_and_kill_switch(demo_client):
    c = demo_client
    c.post("/api/safety", json={"read_only": True})
    assert c.post("/api/orders", json={"ticker": "DEMO-MUNDO", "side": "buy", "quantity": 1}).status_code == 400
    c.post("/api/safety", json={"read_only": False, "password": PW})
    c.post("/api/safety", json={"kill_switch": True})
    assert c.post("/api/orders/preview", json={"ticker": "DEMO-MUNDO", "side": "buy", "quantity": 1}).status_code == 400
    assert c.post("/api/sync", json={}).status_code == 423
    assert c.post("/api/agents/auditor/run").status_code == 423
    assert c.post("/api/chat", json={"message": "hola"}).json()["provider"] in ("error", "Respuesta local (sin IA)")
    assert c.post("/api/safety", json={"kill_switch": False}).status_code == 403
    assert c.post("/api/safety", json={"kill_switch": False, "password": PW}).json()["kill_switch"] is False


def test_manual_transactions_validation(demo_client):
    c = demo_client
    r = c.post("/api/transactions", json={"date": "2026-01-02", "ticker": "DEMO-BETA", "side": "sell", "quantity": 10 ** 6, "price": 1, "currency": "EUR", "fx_to_eur": 1})
    assert r.status_code == 400
    r = c.post("/api/transactions", json={"date": "2026-01-02", "ticker": "NUEVA", "side": "buy", "quantity": 10 ** 6, "price": 100, "currency": "EUR", "fx_to_eur": 1})
    assert r.status_code == 400 and "efectivo" in r.json()["detail"]
    r = c.post("/api/cash", json={"date": "2026-01-02", "type": "deposit", "amount_eur": 100})
    assert r.status_code == 200
    assert c.post("/api/transactions", json={"date": "02-01-2026", "ticker": "X", "side": "buy", "quantity": 1, "price": 1}).status_code == 422


def test_auditor_and_risk_and_reports(demo_client):
    c = demo_client
    a = c.post("/api/agents/auditor/run").json()
    assert a["ok"], [x for x in a["checks"] if not x["ok"]]
    r = c.post("/api/agents/riesgos/run").json()
    assert "findings" in r and len(r["stress"]) == 5
    rep = c.post("/api/reports", json={"kind": "semanal"}).json()
    assert "Patrimonio total" in rep["content"]
    assert c.post("/api/system/backup").status_code == 200


def test_local_chat_answers(demo_client):
    r = demo_client.post("/api/chat", json={"message": "¿Cómo está mi cartera?", "provider": "local"}).json()
    assert "Patrimonio total" in r["answer"]
    r = demo_client.post("/api/chat", json={"message": "¿Cómo quedaría una cartera hipotética con 1.000 € adicionales?", "provider": "local"}).json()
    assert "1.000,00 €" in r["answer"] and "simulación" in r["answer"].lower()


def test_simulator_and_settings_validation(demo_client):
    c = demo_client
    r = c.post("/api/simulate", json={"initial": 1000, "monthly": 0, "years": 10, "inflation": 0, "ter": 0,
                                      "returns": {"central": 0.05}, "runs": 200}).json()
    assert r["scenarios"]["central"]["final"]["value"] == pytest.approx(1000 * 1.05 ** 10, rel=1e-6)
    assert c.put("/api/settings", json={"news_feeds": [{"name": "x", "url": "http://inseguro"}]}).status_code == 400
    assert c.put("/api/settings", json={"broker": "otro"}).status_code == 400
    assert c.put("/api/settings", json={"desconocido": 1}).status_code == 400
    assert c.put("/api/risk/limits", json={"max_order_eur": -1}).status_code == 400


def test_security_headers(demo_client):
    r = demo_client.get("/api/dashboard")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"


def test_presupuesto_registra_aportacion_sin_mover_dinero(demo_client):
    c = demo_client
    antes = c.get("/api/dashboard").json()["summary"]["cash_eur"]
    r = c.post("/api/budget", json={"amount_eur": 2500, "note": "Presupuesto test"})
    assert r.status_code == 200 and r.json()["budget_eur"] >= 2500
    assert abs(r.json()["cash_eur"] - antes - 2500) < 0.01
    assert c.post("/api/budget", json={"amount_eur": -5}).status_code == 400
    assert c.post("/api/budget", json={"amount_eur": "x"}).status_code == 400
    assert c.get("/api/dashboard").json()["profile_budget"] >= 2500


def test_presupuesto_sin_perfil_no_da_el_perfil_por_hecho(demo_client):
    from rim import db
    c = demo_client
    old = db.get_setting("profile", {})
    try:
        db.set_setting("profile", {})
        assert c.post("/api/budget", json={"amount_eur": 1000}).status_code == 200
        assert c.get("/api/dashboard").json()["profile_set"] is False
    finally:
        db.set_setting("profile", old)


def test_comite_no_se_lanza_solo_al_instalar_ni_en_demo(demo_client):
    from rim import config, db, scheduler
    scheduler.init_jobs()
    job = db.q1("SELECT * FROM jobs WHERE name='comite'")
    assert job["last_run"]  # primera reunión automática dentro de un intervalo, no al arrancar
    assert scheduler._due({**job, "last_run": "2000-01-01T00:00:00+00:00"}) is (not config.DEMO)


def test_mercado_sin_conexion_no_inventa_datos(demo_client):
    r = demo_client.get("/api/market")
    assert r.status_code == 200
    d = r.json()
    assert {"indices", "sectores", "macro", "espana", "eeuu", "cripto"} <= {g["key"] for g in d["groups"]}
    assert all(k in {g["key"] for g in d["groups"]} for k, _ in d["tabs"])
    assert d["live"] is False and all(i.get("price") is None for g in d["groups"] for i in g["items"])  # demo = sin red
    assert d["movers"]["count"] >= 1
    assert demo_client.get("/api/market/search?q=apple").status_code == 502
    assert demo_client.post("/api/market/open", json={"symbol": "../etc"}).status_code == 400
    assert demo_client.get("/api/market/chart?symbol=../x").status_code == 400
    g = demo_client.get("/api/market/chart?symbol=^GSPC&period=1y")   # sin red: se dice, no se inventan datos
    assert g.status_code == 200 and g.json()["available"] is False and "candles" not in g.json() and "points" not in g.json()


def test_equipo_y_comite_sin_ia_lo_indica(demo_client, monkeypatch):
    from rim import llm
    monkeypatch.setattr(llm, "claude_path", lambda: None)
    d = demo_client.get("/api/agents").json()
    assert len(d["claude_agents"]) >= 19 and len(d["skills"]) >= 27
    assert any(j["name"] == "comite" for j in d["jobs"])
    r = demo_client.post("/api/agents/comite/run").json()
    assert r["ai"] is False
    acta = demo_client.get("/api/agents").json()["committee"]["content"]
    assert "sin IA" in acta and "CRIBADO POR HORIZONTE" in acta


def test_inversiones_una_a_una_cuadran_con_el_resumen(demo_client):
    d = demo_client.get("/api/dashboard").json()
    inv = d["investments"]
    assert inv and all({"invested_eur", "value_eur", "total_gain_eur", "return_pct", "open"} <= set(i) for i in inv)
    s = d["summary"]
    abiertas = [i for i in inv if i["open"]]
    assert abs(sum(i["value_eur"] for i in abiertas) - s["market_value_eur"]) < 0.01
    assert abs(sum(i["realized_eur"] for i in inv) - s["realized_pnl_eur"]) < 0.01
    assert d["first_deposit"]["amount_eur"] > 0


def test_refuerzos_de_seguridad_informes_ajustes_y_host(demo_client, monkeypatch):
    c = demo_client
    # el tipo de informe forma parte del nombre de un fichero: solo los tres previstos
    for malo in ("x/../../CLAUDE", "..\\..\\x", "anual", "", None, 7):
        assert c.post("/api/reports", json={"kind": malo}).status_code == 400, malo
    assert c.post("/api/reports", json={"kind": "semanal"}).status_code == 200
    from rim import reports
    with pytest.raises(ValueError):
        reports.generate("../fuera")
    # ajustes del asistente: valores acotados y solo claves conocidas
    ok = {"provider": "claude_cli", "claude_model": "claude-opus-4-5[1m]", "claude_skills": True, "timeout_s": 300}
    assert c.put("/api/settings", json={"llm": {**ok, "extra": "<img src=x>"}}).status_code == 200
    assert c.get("/api/settings").json()["llm"] == ok
    for malo in ({**ok, "timeout_s": "\"><script>"}, {**ok, "timeout_s": 0}, {**ok, "timeout_s": True}, {**ok, "claude_model": "--dangerously x"},
                 {**ok, "claude_model": "a" * 200}, {**ok, "provider": "otro"}, "texto", [1]):
        assert c.put("/api/settings", json={"llm": malo}).status_code == 400, malo
    assert c.get("/api/settings").json()["llm"] == ok                       # un intento rechazado no cambia nada
    assert c.put("/api/settings", json={"llm": {**ok, "claude_skills": "sí"}}).json()["llm"]["claude_skills"] is False
    assert c.put("/api/settings", json={"news_feeds": "https://x"}).status_code == 400
    assert c.put("/api/settings", json={"news_feeds": ["https://x"]}).status_code == 400
    assert c.put("/api/settings", json={"fee_model": "gratis"}).status_code == 400
    assert c.put("/api/settings", json={"sec_contact": "a\r\nX-Inyectada: 1"}).status_code == 400
    # el nombre de host del cliente de pruebas no se admite fuera de las pruebas
    from rim import main
    monkeypatch.setattr(main, "ALLOWED_HOSTS", {"127.0.0.1", "localhost"})
    assert c.get("/api/auth/status").status_code == 403
    assert c.get("/api/auth/status", headers={"host": "127.0.0.1:8765"}).status_code == 200
    assert c.get("/api/auth/status", headers={"host": "evil.example"}).status_code == 403
