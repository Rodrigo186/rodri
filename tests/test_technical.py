import math

from rim import technical


def test_sma_ema_rsi_basicos():
    v = [float(i) for i in range(1, 31)]
    assert technical.sma(v, 5)[4] == 3.0 and technical.sma(v, 5)[3] is None
    e = technical.ema(v, 10)
    assert e[9] == 5.5 and e[-1] > e[-2]
    r = technical.rsi(v)
    assert r[-1] == 100.0  # solo subidas
    zig = [100 + (1 if i % 2 else -1) for i in range(40)]
    assert 40 < technical.rsi(zig)[-1] < 60


def test_forward_stats_distribucion():
    v = [100 * (1.001 ** i) for i in range(600)]  # siempre sube
    s = technical.forward_stats(v, 21)
    assert s["prob_loss"] == 0 and math.isclose(s["p50"], 1.001 ** 21 - 1, rel_tol=1e-9)
    assert technical.forward_stats(v[:100], 21) is None  # pocas muestras


def test_puntuaciones_por_horizonte_sin_datos():
    assert technical.horizon_scores(None, None, None) == {}
    hs = technical.horizon_scores(None, {"score": 8}, {"pe": 20, "fcf_yield": 0.05})
    assert hs["largo"]["score"] == 10.0


def test_backtest_demo(demo_client):
    r = demo_client.post("/api/backtest", json={"weights": {"DEMO-ALFA": 1, "DEMO-MUNDO": 1}, "years": 2})
    b = r.json()
    assert r.status_code == 200 and b["available"] and b["weights"]["DEMO-ALFA"] == 0.5
    assert b["final"] > 0 and -1 < b["max_drawdown"] <= 0 and "SIMULADO" in b["note"]
    assert demo_client.post("/api/backtest", json={"weights": {}}).status_code == 400
    t = demo_client.get("/api/asset/DEMO-ALFA/technical").json()
    assert t["available"] and set(t["horizons"]) == {"corto", "medio", "largo"}
