"""Datos de DEMOSTRACIÓN totalmente ficticios (empresas, precios y noticias inventados y marcados).

Solo se usan con `--demo` (base de datos separada data/demo.db, sin acceso a la red) para probar la
plataforma y las órdenes con dinero ficticio. Nunca se mezclan con tus datos reales.
"""
from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta

from . import config, db

FICTIONAL = [
    ("DEMO-ALFA", "Alfa Robótica (FICTICIA)", "stock", "Tecnología", "EE. UU.", "USD", 80.0, 0.11, 0.30),
    ("DEMO-BETA", "Beta Energía (FICTICIA)", "stock", "Utilities", "España", "EUR", 12.0, 0.04, 0.18),
    ("DEMO-GAMA", "Gama Salud (FICTICIA)", "stock", "Salud", "EE. UU.", "USD", 150.0, 0.07, 0.22),
    ("DEMO-MUNDO", "ETF Mundial (FICTICIO)", "etf", "Diversificado", "Global", "EUR", 100.0, 0.06, 0.15),
]


def populate(years: int = 3, seed: int = 7) -> None:
    assert config.DEMO, "Los datos ficticios solo se cargan en modo demostración"
    if db.q1("SELECT 1 FROM transactions LIMIT 1"):
        return
    rng = random.Random(seed)
    start = date.today() - timedelta(days=365 * years)
    days = [start + timedelta(days=i) for i in range((date.today() - start).days + 1)]
    bdays = [d for d in days if d.weekday() < 5]
    with db.tx() as c:
        c.execute("DELETE FROM watchlist")
        for tk, name, typ, sector, country, ccy, p0, mu, vol in FICTIONAL:
            c.execute("INSERT OR REPLACE INTO instruments(ticker,name,type,sector,country,currency,description,yahoo_symbol) VALUES(?,?,?,?,?,?,?,?)",
                      (tk, name, typ, sector, country, ccy, "Empresa ficticia para pruebas. Ningún dato es real.", tk))
            p = p0
            for d in bdays:
                p *= math.exp((mu - vol * vol / 2) / 252 + vol / math.sqrt(252) * rng.gauss(0, 1))
                c.execute("INSERT INTO prices(ticker,date,close,currency,source) VALUES(?,?,?,?,?)", (tk, d.isoformat(), round(p, 4), ccy, "DEMO"))
            prev = c.execute("SELECT close FROM prices WHERE ticker=? ORDER BY date DESC LIMIT 1 OFFSET 1", (tk,)).fetchone()[0]
            c.execute("INSERT OR REPLACE INTO quotes(ticker,price,prev_close,currency,ts,source,check_source,check_price,check_diff_pct) VALUES(?,?,?,?,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'),?,?,?,?)",
                      (tk, round(p, 4), prev, ccy, "DEMO (ficticio)", "DEMO", round(p * 1.001, 4), 0.001))
            c.execute("INSERT OR IGNORE INTO watchlist(ticker,note) VALUES(?,?)", (tk, "Demo"))
        r = 1.08
        for d in days:
            r *= math.exp(0.004 * rng.gauss(0, 1) / math.sqrt(1))
            r = min(max(r, 0.95), 1.25)
            c.execute("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,?)", (d.isoformat(), "USD", round(r, 5), "DEMO"))
        for ccy, v in (("GBP", 0.85), ("CHF", 0.94)):
            c.execute("INSERT INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,?)", (date.today().isoformat(), ccy, v, "DEMO"))

    def px(tk, d):
        return db.q1("SELECT close FROM prices WHERE ticker=? AND date<=? ORDER BY date DESC LIMIT 1", (tk, d))["close"]

    def fxr(d):
        return 1 / db.q1("SELECT per_eur FROM fx_rates WHERE currency='USD' AND date<=? ORDER BY date DESC LIMIT 1", (d,))["per_eur"]

    d0 = bdays[0].isoformat()
    db.run("INSERT INTO cash_movements(date,type,amount_eur,source,note) VALUES(?,?,?,?,?)", (d0, "deposit", 10000, "demo", "Aportación inicial (ficticia)"))
    buys = [("DEMO-MUNDO", 40), ("DEMO-ALFA", 20), ("DEMO-BETA", 120), ("DEMO-GAMA", 10)]
    for tk, q in buys:
        ccy = next(f[5] for f in FICTIONAL if f[0] == tk)
        db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur,source) VALUES(?,?,?,?,?,?,?,?,?)",
               (d0, tk, "buy", q, px(tk, d0), ccy, fxr(d0) if ccy == "USD" else 1.0, 1.0, "demo"))
    for i, d in enumerate(bdays[20::21]):
        ds = d.isoformat()
        db.run("INSERT INTO cash_movements(date,type,amount_eur,source,note) VALUES(?,?,?,?,?)", (ds, "deposit", 300, "demo", "Aportación mensual (ficticia)"))
        db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur,source) VALUES(?,?,?,?,?,?,?,?,?)",
               (ds, "DEMO-MUNDO", "buy", round(280 / px("DEMO-MUNDO", ds), 4), px("DEMO-MUNDO", ds), "EUR", 1.0, 1.0, "demo"))
        if i % 3 == 2:
            db.run("INSERT INTO cash_movements(date,type,amount_eur,ticker,source,note) VALUES(?,?,?,?,?,?)",
                   (ds, "dividend", 18.5, "DEMO-BETA", "demo", "Dividendo (ficticio)"))
    ds = bdays[len(bdays) // 2].isoformat()
    db.run("INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur,source) VALUES(?,?,?,?,?,?,?,?,?)",
           (ds, "DEMO-BETA", "sell", 40, px("DEMO-BETA", ds), "EUR", 1.0, 1.0, "demo"))
    for i, (title, cats, tks, imp) in enumerate([
        ("[DEMO] Alfa Robótica supera previsiones y eleva sus previsiones anuales", ["mis-inversiones", "tecnologia"], ["DEMO-ALFA"], "posible positivo"),
        ("[DEMO] Investigación regulatoria sobre Gama Salud por precios", ["mis-inversiones"], ["DEMO-GAMA"], "posible negativo"),
        ("[DEMO] El banco central ficticio mantiene los tipos", ["economia"], [], "incierto"),
        ("[DEMO] Avances en IA generativa en la industria ficticia", ["ia", "tecnologia"], [], "incierto"),
        ("[DEMO] Los mercados ficticios cierran la semana al alza", ["mercados"], [], "incierto")]):
        db.run("""INSERT OR IGNORE INTO news(url,title,source,published,summary,categories,tickers,impact,impact_note,feed)
                  VALUES(?,?,?,datetime('now',?),?,?,?,?,?,?)""",
               (f"https://example.invalid/demo/{i}", title, "Fuente DEMO", f"-{i * 5} hours", "Noticia ficticia para pruebas.",
                json.dumps(cats), json.dumps(tks), imp, "Estimación automática (demo).", "demo"))
    db.set_setting("last_sync", date.today().isoformat() + "T00:00:00+00:00")
    db.set_setting("profile", {"budget_eur": 15000, "monthly_eur": 300, "horizon_years": 15, "risk_tolerance": "media",
                               "goals": "Demostración", "liquidity_reserve_eur": 3000})
