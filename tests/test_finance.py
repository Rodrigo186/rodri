"""Pruebas unitarias de los cálculos financieros (verificados a mano)."""
import math

import pytest

from rim import finance, risk, simulator


def tx(d, t, side, q, p, ccy="EUR", fx=1.0, fee=0.0, i=0):
    return {"id": i, "date": d, "ticker": t, "side": side, "quantity": q, "price": p, "currency": ccy, "fx_to_eur": fx, "fees_eur": fee}


def cash(d, typ, a, i=0):
    return {"id": i, "date": d, "type": typ, "amount_eur": a}


def test_fifo_cost_cash_and_realized():
    txs = [tx("2024-01-02", "A", "buy", 10, 100, fee=2, i=1), tx("2024-02-01", "A", "buy", 10, 120, fee=2, i=2),
           tx("2024-03-01", "A", "sell", 15, 130, fee=3, i=3)]
    b = finance.build_book(txs, [cash("2024-01-01", "deposit", 5000)])
    # Lote 1 completo (1002) + mitad del lote 2 (1202/2 = 601) = 1603 de coste; ingreso 15*130-3 = 1947
    r = b.realized[0]
    assert r.cost_eur == pytest.approx(1603.0)
    assert r.proceeds_eur == pytest.approx(1947.0)
    assert r.gain_eur == pytest.approx(344.0)
    lot = b.lots["A"][0]
    assert lot.qty == pytest.approx(5) and lot.cost_eur == pytest.approx(601.0)
    # efectivo: 5000 - 1002 - 1202 + 1947
    assert b.cash_eur == pytest.approx(4743.0)
    assert b.contributed_eur == 5000 and b.fees_eur == 7


def test_multicurrency_positions_and_summary():
    txs = [tx("2024-01-02", "US", "buy", 10, 100, ccy="USD", fx=0.9, fee=1, i=1)]
    b = finance.build_book(txs, [cash("2024-01-01", "deposit", 2000), cash("2024-06-01", "dividend", 5)])
    quotes = {"US": {"price": 110.0, "prev_close": 100.0, "currency": "USD", "ts": "2024-06-02T00:00:00+00:00"}}
    pos = finance.positions(b, quotes, {"USD": 1.10, "EUR": 1.0}, {"US": {"name": "US Co", "type": "stock"}})
    p = pos[0]
    assert p["cost_eur"] == pytest.approx(901.0)          # 10*100*0.9 + 1
    assert p["market_value_eur"] == pytest.approx(1000.0)  # 10*110/1.10
    assert p["pnl_eur"] == pytest.approx(99.0)
    assert p["avg_price"] == pytest.approx(100.0)
    assert p["day_change_pct"] == pytest.approx(0.10)
    s = finance.summary(b, pos)
    assert s["cash_eur"] == pytest.approx(2000 - 901 + 5)
    assert s["total_eur"] == pytest.approx(1000 + 1104)
    assert s["total_pnl_eur"] == pytest.approx(104.0)
    assert s["total_return_pct"] == pytest.approx(104 / 2000)


def test_gbp_pence_conversion():
    assert finance.norm_ccy("GBp", 250.0) == ("GBP", 2.5)
    b = finance.build_book([tx("2024-01-02", "L", "buy", 100, 250, ccy="GBp", fx=1.15)], [cash("2024-01-01", "deposit", 1000)])
    assert b.lots["L"][0].cost_eur == pytest.approx(100 * 2.5 * 1.15)


def test_oversell_is_capped_and_warned():
    b = finance.build_book([tx("2024-01-02", "A", "buy", 1, 10, i=1), tx("2024-01-03", "A", "sell", 2, 10, i=2)],
                           [cash("2024-01-01", "deposit", 100)])
    assert b.warnings and "A" not in b.lots
    assert b.cash_eur == pytest.approx(100)  # solo se computa la acción existente


def test_twr_removes_flows():
    hist = [{"date": "2024-01-01", "total_eur": 1000}, {"date": "2024-01-02", "total_eur": 1100},
            {"date": "2024-01-03", "total_eur": 2200}]
    # el día 3 entra una aportación de 1000: 1100+1000 -> 2200 = +4,76 %
    r = finance.twr(hist, {"2024-01-03": 1000})
    assert r == pytest.approx(1.1 * (2200 / 2100) - 1)


def test_xirr_simple():
    r = finance.xirr([("2020-01-01", -1000), ("2021-01-01", 1100)])
    assert r == pytest.approx(0.0997, abs=2e-3)  # 366 días (año bisiesto) ≈ 10 %


def test_history_reconstruction_and_partial_flag():
    txs = [tx("2024-01-02", "A", "buy", 10, 10, i=1)]
    cms = [cash("2024-01-01", "deposit", 200)]
    ps = {"A": finance.Series([("2024-01-02", 10.0), ("2024-01-04", 12.0)])}
    h = finance.reconstruct_history(txs, cms, ps, {}, {"A": "EUR"}, "2024-01-05")
    assert [x["total_eur"] for x in h] == [200, 200, 200, 220, 220]
    h2 = finance.reconstruct_history(txs, cms, {}, {}, {"A": "EUR"}, "2024-01-03")
    assert h2[-1]["partial"] is True


def test_spanish_savings_tax_brackets():
    assert risk.spanish_savings_tax(6000) == pytest.approx(1140)
    assert risk.spanish_savings_tax(10000) == pytest.approx(1140 + 4000 * 0.21)
    assert risk.spanish_savings_tax(60000) == pytest.approx(1140 + 44000 * 0.21 + 10000 * 0.23)
    assert risk.spanish_savings_tax(-50) == 0


def test_two_month_rule_detection():
    realized = [{"date": "2024-03-01", "ticker": "A", "gain_eur": -100, "buy_dates": ["2023-01-01"]}]
    txs = [{"ticker": "A", "side": "buy", "date": "2024-03-20"}]
    rep = risk.tax_report(realized, 0, 2024, txs)
    assert rep["two_month_rule_warnings"] and rep["realized_losses_eur"] == -100


def test_projection_matches_closed_form():
    s = simulator.project(1000, 0, 10, 0.06, inflation=0.02)
    assert s[-1]["value"] == pytest.approx(1000 * 1.06 ** 10, rel=1e-9)
    assert s[-1]["real_value"] == pytest.approx(1000 * 1.06 ** 10 / 1.02 ** 10, rel=1e-9)
    s2 = simulator.project(0, 100, 1, 0.0)
    assert s2[-1]["value"] == pytest.approx(1200) and s2[-1]["contributed"] == 1200


def test_monte_carlo_mean_close_to_assumption():
    mc = simulator.monte_carlo(10000, 0, 10, 0.06, 0.15, runs=4000, seed=1)
    finals = mc["years"][-1]
    # mediana lognormal ≈ 10000·exp((ln1.06 − σ²/2)·10)  (la volatilidad reduce la mediana)
    expected_median = 10000 * math.exp((math.log(1.06) - 0.15 ** 2 / 2) * 10)
    assert finals["p50"] == pytest.approx(expected_median, rel=0.06)
    assert finals["p10"] < finals["p50"] < finals["p90"]


def test_max_drawdown_and_cagr():
    assert finance.max_drawdown([100, 120, 60, 130]) == pytest.approx(-0.5)
    assert finance.cagr(100, 200, 10) == pytest.approx(2 ** 0.1 - 1)


def test_rentabilidades_periodo_none_si_historico_parcial():
    h = [{"date": "2026-01-01", "total_eur": 1000, "partial": True},
         {"date": "2026-06-01", "total_eur": 1100, "partial": True},
         {"date": "2026-06-02", "total_eur": 1200, "partial": False}]
    r = finance.period_returns(h, {"2026-01-01": 1000}, "2026-06-02")
    assert r["daily"] is None and r["month"] is None and r["since_inception_twr"] is None
