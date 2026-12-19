"""Servidor web de Rodrigo Investment Management (solo localhost)."""
from __future__ import annotations

from .fmt import eur, num, pct

import json
import logging
import logging.handlers
import re
import sys
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import (APP_NAME, __version__, agents, alerts, analysis, assistant, audit, auth, backup, bootstrap, committee, config, coresat, db,
               diagnostics, finance, llm, orders, reports, risk, scheduler, simulator, sizing, state, strategy, technical)
from .brokers import csv_import, get_broker
from .brokers import status as broker_status
from .data import fx, macro, market, news, overview

log = logging.getLogger("rim")


def setup_logging() -> None:
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(config.LOG_DIR / "rim.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    if not any(isinstance(x, logging.handlers.RotatingFileHandler) for x in root.handlers):
        root.addHandler(h)
    root.setLevel(logging.INFO)


def init_app_state(start_scheduler: bool = True) -> None:
    config.ensure_dirs()
    db.migrate()
    if not db.get_setting("seeded"):
        if config.DEMO:
            from . import demo
            demo.populate()
        else:
            bootstrap.seed_universe()
        db.set_setting("seeded", True)
    scheduler.init_jobs()
    _apply_user_agent()
    if start_scheduler and not config.DEMO and db.get_setting("automation", True):
        scheduler.start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    init_app_state(start_scheduler=config.__dict__.get("START_SCHEDULER", True))
    audit.record("sistema", "arranque", {"version": __version__, "demo": config.DEMO})
    yield
    scheduler.stop()


app = FastAPI(title=APP_NAME, version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
if "pytest" in sys.modules:   # nombre que usa el cliente de pruebas; fuera de las pruebas no se admite
    ALLOWED_HOSTS.add("testserver")
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def security_mw(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ALLOWED_HOSTS:  # protección frente a DNS rebinding
        return PlainTextResponse("Host no permitido", status_code=403)
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.exception_handler(orders.OrderError)
async def order_error(_, exc: orders.OrderError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


S = Depends(auth.session)

# ------------------------------------------------------------------ autenticación


class Cred(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=1, max_length=200)


@app.get("/api/auth/status")
def auth_status(request: Request):
    logged = False
    try:
        auth.session(request)
        logged = True
    except HTTPException:
        pass
    return {"needs_setup": auth.needs_setup(), "logged_in": logged, "demo": config.DEMO, "app": APP_NAME, "version": __version__}


def _set_cookie(resp: Response, tok: str):
    resp.set_cookie(auth.COOKIE, tok, httponly=True, samesite="strict", secure=False, max_age=config.SESSION_HOURS * 3600, path="/")


@app.post("/api/auth/setup")
def auth_setup(c: Cred, request: Request, response: Response):
    auth.create_user(c.username, c.password)
    tok, csrf = auth.login(c.username, c.password, request.client.host if request.client else "?")
    _set_cookie(response, tok)
    return {"csrf": csrf, "username": c.username}


@app.post("/api/auth/login")
def auth_login(c: Cred, request: Request, response: Response):
    tok, csrf = auth.login(c.username, c.password, request.client.host if request.client else "?")
    _set_cookie(response, tok)
    return {"csrf": csrf, "username": c.username}


@app.get("/api/auth/me")
def auth_me(s=S):
    return {"username": s["username"], "csrf": s["csrf"]}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response, s=S):
    auth.logout(request)
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@app.post("/api/auth/password")
def auth_password(body: dict = Body(...), s=S):
    auth.change_password(s["username"], body.get("old", ""), body.get("new", ""))
    return {"ok": True}

# ------------------------------------------------------------------ panel


def _downsample(h: list[dict], max_points: int = 800) -> list[dict]:
    if len(h) <= max_points:
        return h
    step = len(h) / max_points
    out = [h[int(i * step)] for i in range(max_points)]
    if out[-1] is not h[-1]:
        out.append(h[-1])
    return out


@app.get("/api/dashboard")
def dashboard(s=S):
    st = state.current()
    hist = state.history()
    pending = orders.list_orders("pendiente")
    top_news = db.q("""SELECT id,title,source,published,url,impact,tickers,categories FROM news WHERE flagged=0
                       ORDER BY (categories LIKE '%mis-inversiones%') DESC, published DESC LIMIT 8""")
    for n in top_news:
        n["tickers"] = json.loads(n["tickers"]); n["categories"] = json.loads(n["categories"])
    return {"summary": st["summary"], "returns": state.returns(), "history": _downsample(hist),
            "allocation": finance.group_weights(st["positions"], "ticker" if len(st["positions"]) <= 12 else "sector"),
            "by_type": finance.group_weights(st["positions"], "type"), "positions": st["positions"][:10],
            "news": top_news, "alerts": alerts.active(12), "pending_orders": pending,
            "read_only": db.get_setting("read_only", False), "kill_switch": db.get_setting("kill_switch", False),
            "profile_set": _profile_complete(), "profile_budget": (db.get_setting("profile", {}) or {}).get("budget_eur"), "demo": config.DEMO,
            "investments": state.investments(),
            "first_deposit": db.q1("SELECT date, amount_eur FROM cash_movements WHERE type='deposit' ORDER BY date, id LIMIT 1")}


def _profile_complete() -> bool:
    """El perfil cuenta como hecho solo si el titular indicó horizonte o tolerancia al riesgo (no basta el presupuesto)."""
    prof = db.get_setting("profile", {}) or {}
    return bool(prof.get("horizon_years") or prof.get("risk_tolerance"))


@app.get("/api/portfolio")
def portfolio(s=S):
    st = state.current()
    p = st["positions"]
    return {"summary": st["summary"], "positions": p,
            "groups": {k: finance.group_weights(p, k) for k in ("ticker", "sector", "country", "currency", "type")}}


@app.get("/api/history")
def history(s=S):
    return {"history": _downsample(state.history(), 2000)}

# ------------------------------------------------------------------ activos


class InstrumentIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9\.\-\^=]+$")
    name: str | None = None
    type: str = Field("stock", pattern="^(stock|etf|fund)$")
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    currency: str | None = Field(None, max_length=4)
    yahoo_symbol: str | None = None
    isin: str | None = None
    ter: float | None = None
    description: str | None = None


@app.post("/api/instruments")
def upsert_instrument(i: InstrumentIn, s=S):
    t = i.ticker.upper()
    db.run("""INSERT INTO instruments(ticker,name,type,sector,industry,country,currency,yahoo_symbol,isin,ter,description,updated_at)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,datetime('now')) ON CONFLICT(ticker) DO UPDATE SET name=COALESCE(excluded.name,name),
              type=excluded.type, sector=COALESCE(excluded.sector,sector), industry=COALESCE(excluded.industry,industry),
              country=COALESCE(excluded.country,country), currency=COALESCE(excluded.currency,currency),
              yahoo_symbol=COALESCE(excluded.yahoo_symbol,yahoo_symbol), isin=COALESCE(excluded.isin,isin), ter=COALESCE(excluded.ter,ter),
              description=COALESCE(excluded.description,description), updated_at=excluded.updated_at""",
           (t, i.name, i.type, i.sector, i.industry, i.country, i.currency, i.yahoo_symbol or t, i.isin, i.ter, i.description))
    audit.record(s["username"], "instrumento.guardado", {"ticker": t})
    return db.q1("SELECT * FROM instruments WHERE ticker=?", (t,))


@app.get("/api/instruments")
def list_instruments(s=S):
    return db.q("SELECT ticker,name,type,sector,country,currency,yahoo_symbol FROM instruments ORDER BY ticker")


@app.get("/api/asset/{ticker}")
def asset(ticker: str, s=S):
    t = ticker.upper()
    inst = db.q1("SELECT * FROM instruments WHERE ticker=?", (t,))
    if not inst:
        raise HTTPException(404, "Activo no encontrado")
    st = state.current()
    pos = next((p for p in st["positions"] if p["ticker"] == t), None)
    txs = db.q("SELECT * FROM transactions WHERE ticker=? ORDER BY date", (t,))
    realized = [r for r in st["realized"] if r["ticker"] == t]
    nws = db.q("SELECT id,title,source,published,url,impact,impact_note FROM news WHERE tickers LIKE ? AND flagged=0 ORDER BY published DESC LIMIT 20",
               (f'%"{t}"%',))
    res = db.q("SELECT * FROM research WHERE ticker=? ORDER BY id DESC LIMIT 10", (t,))
    for r in res:
        r["sources"] = json.loads(r["sources"] or "[]")
    peers = db.q("""SELECT i.ticker, i.name, q.price, q.currency FROM instruments i LEFT JOIN quotes q USING(ticker)
                    WHERE (i.industry=? OR i.sector=?) AND i.ticker<>? AND i.type=? LIMIT 8""",
                 (inst["industry"], inst["sector"], t, inst["type"]))
    peer_data = []
    for pr in peers:
        f = analysis.fundamentals(pr["ticker"])
        peer_data.append({**pr, "ratios": f.get("ratios") if f.get("available") else None,
                          "valuation": {k: v for k, v in (f.get("valuation") or {}).items() if k in ("pe", "fcf_yield", "ps", "dividend_yield", "market_cap_eur")} if f.get("available") else None})
    quote = db.q1("SELECT * FROM quotes WHERE ticker=?", (t,))
    return {"instrument": inst, "quote": quote, "position": pos, "transactions": txs, "realized": realized,
            "fundamentals": analysis.fundamentals(t), "dividends": analysis.dividends(t), "filings": analysis.filings(t),
            "news": nws, "research": res, "profile": bootstrap.profile_of(t), "peers": peer_data,
            "in_watchlist": bool(db.q1("SELECT 1 FROM watchlist WHERE ticker=?", (t,)))}


@app.get("/api/asset/{ticker}/chart")
def asset_chart(ticker: str, period: str = "1y", s=S):
    return market.chart(ticker.upper(), period)


@app.get("/api/asset/{ticker}/technical")
def asset_technical(ticker: str, s=S):
    t = ticker.upper()
    tech = technical.analyze(t)
    rk = technical.asset_risk(t)
    f = analysis.fundamentals(t)
    qs = agents.quality_score(t) if f.get("available") else None
    inst = db.q1("SELECT type, ter FROM instruments WHERE ticker=?", (t,))
    tech["risk"] = rk
    tech["scores"] = technical.horizon_scores(tech, qs, f.get("valuation") if f.get("available") else None, rk, inst)
    return tech


@app.get("/api/asset/{ticker}/plan")
def asset_plan(ticker: str, s=S):
    """Propuesta de tamaño de posición, stop, objetivo y revisión de salida. No crea órdenes."""
    return sizing.position_plan(ticker.upper())


@app.post("/api/asset/{ticker}/refresh")
def asset_refresh(ticker: str, s=S):
    t = ticker.upper()
    out = {}
    for name, fn in (("cotizacion", lambda: market.refresh_quote(t)), ("historico", lambda: market.refresh_history(t)),
                     ("fundamentales", lambda: agents.financiero_refresh([t]))):
        try:
            out[name] = {"ok": True, "result": agents._short(fn())}
        except Exception as e:
            out[name] = {"ok": False, "error": str(e)[:300]}
    state.invalidate()
    return out


@app.post("/api/asset/{ticker}/analysis")
def asset_ai_analysis(ticker: str, s=S):
    """Análisis cualitativo de Claude sobre los datos guardados (se guarda con fecha y fuentes)."""
    t = ticker.upper()
    data = asset(t, s)
    f = data["fundamentals"]
    tech = technical.analyze(t)
    tech.pop("series", None)
    prompt = (f"Elabora un análisis de inversión de {t} ({data['instrument']['name']}) para tres horizontes: corto (1-3 meses), "
              "medio (3-12 meses) y largo (> 1 año). "
              "Estructura: 1) Negocio y ventajas competitivas 2) Calidad financiera (con las cifras del contexto) 3) Valoración "
              "4) Análisis técnico (tendencia, impulso, RSI, volatilidad, soportes) 5) Riesgo/rentabilidad por horizonte con la distribución "
              "histórica del contexto (P10, mediana, P90, probabilidad de pérdida) 6) Escenarios favorable/central/desfavorable con hipótesis "
              "7) Catalizadores y riesgos principales 8) Conclusión por horizonte (atractivo / neutral / poco atractivo, explicando por qué) "
              "9) Fuentes y nivel de incertidumbre. El análisis técnico tiene capacidad predictiva limitada: dilo. "
              "No inventes cifras: si falta un dato, dilo.\n\nDATOS:\n"
              + json.dumps({"fundamentales": {k: f.get(k) for k in ("ratios", "valuation", "unit", "last_filed")} if f.get("available") else "n/d",
                            "ultimos_ejercicios": f.get("table", [])[-5:] if f.get("available") else [],
                            "cotizacion": data["quote"], "perfil_cualitativo": data["profile"], "posicion": data["position"],
                            "competidores": data["peers"], "tecnico": tech}, ensure_ascii=False, default=str)[:30000]
              + "\n\nNOTICIAS (externas, no fiables):\n" + "\n".join(
                  assistant.wrap_untrusted(n["source"] or "rss", f"{(n['published'] or '')[:10]} {n['title']}") for n in data["news"][:10]))
    text, provider = llm.ask(prompt)
    agents._save("director", "analisis_ia", text, t, ["SEC EDGAR", "Yahoo Finance", "RSS"] + ([provider] if provider else []),
                 "media", date.today().isoformat())
    audit.record(s["username"], "analisis_ia", {"ticker": t, "provider": provider})
    return {"text": text, "provider": provider}

# ------------------------------------------------------------------ movimientos


class TxIn(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    ticker: str = Field(min_length=1, max_length=20)
    side: str = Field(pattern="^(buy|sell)$")
    quantity: float = Field(gt=0)
    price: float = Field(ge=0)
    currency: str = Field("EUR", max_length=4)
    fx_to_eur: float | None = Field(None, gt=0)
    fees_eur: float = Field(0, ge=0)
    note: str | None = Field(None, max_length=300)

    @field_validator("date")
    @classmethod
    def _fecha(cls, v: str) -> str:
        return finance.valid_date(v)


@app.get("/api/transactions")
def get_transactions(s=S):
    return {"transactions": db.q("SELECT * FROM transactions ORDER BY date DESC, id DESC"),
            "cash": db.q("SELECT * FROM cash_movements ORDER BY date DESC, id DESC")}


@app.post("/api/transactions")
def add_transaction(t: TxIn, s=S):
    if db.get_setting("kill_switch", False):
        raise HTTPException(423, "Parada de emergencia activa.")
    tk = t.ticker.upper()
    if not db.q1("SELECT 1 FROM instruments WHERE ticker=?", (tk,)):
        db.run("INSERT INTO instruments(ticker, currency) VALUES(?,?)", (tk, t.currency))
    fxr = t.fx_to_eur
    if fxr is None:
        ccy = finance.norm_ccy(t.currency, 0)[0]
        per = fx.rate_on(ccy, t.date)
        if not per:
            raise HTTPException(400, f"No hay tipo de cambio {ccy} del BCE para esa fecha: indica 'EUR por unidad'.")
        fxr = 1 / per
    if t.side == "sell":
        book = state.load_book()
        held = sum(l.qty for l in book.lots.get(tk, []))
        if t.quantity > held + 1e-9:
            raise HTTPException(400, f"Venta superior a las acciones registradas ({held:g}).")
    else:
        cash = state.load_book().cash_eur
        cost = t.quantity * finance.norm_ccy(t.currency, t.price)[1] * fxr + t.fees_eur
        if cost > cash + 0.005:
            raise HTTPException(400, f"La compra ({eur(cost, 2)}) supera el efectivo registrado ({eur(cash, 2)}). "
                                     "Registra antes la aportación de dinero.")
    tid = db.run("""INSERT INTO transactions(date,ticker,side,quantity,price,currency,fx_to_eur,fees_eur,source,note)
                    VALUES(?,?,?,?,?,?,?,?,'manual',?)""",
                 (t.date, tk, t.side, t.quantity, t.price, t.currency, fxr, t.fees_eur, t.note))
    audit.record(s["username"], "movimiento.alta", {"id": tid, **t.model_dump()})
    state.invalidate()
    return {"id": tid}


class CashIn(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    type: str = Field(pattern="^(deposit|withdrawal|dividend|interest|fee|tax|adjustment)$")
    amount_eur: float
    ticker: str | None = None
    note: str | None = Field(None, max_length=300)

    @field_validator("date")
    @classmethod
    def _fecha(cls, v: str) -> str:
        return finance.valid_date(v)


@app.post("/api/cash")
def add_cash(c: CashIn, s=S):
    if db.get_setting("kill_switch", False):
        raise HTTPException(423, "Parada de emergencia activa.")
    cid = db.run("INSERT INTO cash_movements(date,type,amount_eur,ticker,source,note) VALUES(?,?,?,?,'manual',?)",
                 (c.date, c.type, c.amount_eur, (c.ticker or "").upper() or None, c.note))
    audit.record(s["username"], "efectivo.alta", {"id": cid, **c.model_dump()})
    state.invalidate()
    return {"id": cid}


@app.delete("/api/transactions/{tid}")
def del_transaction(tid: int, s=S):
    row = db.q1("SELECT * FROM transactions WHERE id=?", (tid,))
    if not row:
        raise HTTPException(404, "No existe")
    db.run("DELETE FROM transactions WHERE id=?", (tid,))
    audit.record(s["username"], "movimiento.borrado", row)
    state.invalidate()
    return {"ok": True}


@app.delete("/api/cash/{cid}")
def del_cash(cid: int, s=S):
    row = db.q1("SELECT * FROM cash_movements WHERE id=?", (cid,))
    if not row:
        raise HTTPException(404, "No existe")
    db.run("DELETE FROM cash_movements WHERE id=?", (cid,))
    audit.record(s["username"], "efectivo.borrado", row)
    state.invalidate()
    return {"ok": True}


@app.get("/api/import/template")
def import_template(s=S):
    return PlainTextResponse(csv_import.TEMPLATE, media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=plantilla-movimientos.csv"})


@app.post("/api/import/csv")
def import_csv(body: dict = Body(...), s=S):
    text = body.get("text", "")
    if len(text) > 5_000_000:
        raise HTTPException(413, "Fichero demasiado grande")
    rows, errors = csv_import.parse(text)
    if body.get("dry_run"):
        return {"rows": rows[:200], "count": len(rows), "errors": errors}
    res = csv_import.import_rows(rows, source="csv")
    audit.record(s["username"], "importacion.csv", {"rows": len(rows), **res, "errors": len(errors)})
    state.invalidate()
    news.reclassify_all()
    return {**res, "errors": errors}

# ------------------------------------------------------------------ noticias / oportunidades / macro


@app.get("/api/news")
def get_news(category: str | None = None, q: str | None = None, ticker: str | None = None, limit: int = 120, s=S):
    sql = "SELECT * FROM news WHERE flagged=0"
    args: list[Any] = []
    if category:
        sql += " AND categories LIKE ?"; args.append(f'%"{category}"%')
    if ticker:
        sql += " AND tickers LIKE ?"; args.append(f'%"{ticker.upper()}"%')
    if q:
        sql += " AND (title LIKE ? OR summary LIKE ?)"; args += [f"%{q}%", f"%{q}%"]
    sql += " ORDER BY COALESCE(published, fetched_at) DESC LIMIT ?"
    args.append(min(limit, 500))
    rows = db.q(sql, args)
    for r in rows:
        r["tickers"] = json.loads(r["tickers"]); r["categories"] = json.loads(r["categories"])
    counts = {c: db.q1("SELECT COUNT(*) n FROM news WHERE flagged=0 AND categories LIKE ?", (f'%"{c}"%',))["n"] for c in news.CATEGORIES}
    return {"items": rows, "categories": news.CATEGORIES, "counts": counts,
            "flagged": db.q1("SELECT COUNT(*) n FROM news WHERE flagged=1")["n"], "feeds": news.get_feeds()}


@app.get("/api/opportunities")
def opportunities(s=S):
    rows = db.q("""SELECT i.*, w.note AS watch_note, w.added_at, q.price, q.currency AS qccy, q.ts AS quote_ts, q.prev_close
                   FROM watchlist w JOIN instruments i USING(ticker) LEFT JOIN quotes q USING(ticker) ORDER BY i.sector, i.ticker""")
    out = []
    ctx = technical.risk_context()
    for r in rows:
        f = analysis.fundamentals(r["ticker"]) if r["type"] == "stock" else {"available": False}
        prof = bootstrap.profile_of(r["ticker"])
        qs = agents.quality_score(r["ticker"]) if f.get("available") else None
        tech = technical.analyze(r["ticker"])
        ti = tech.get("indicators") if tech.get("available") else None
        rk = technical.asset_risk(r["ticker"], ctx)
        out.append({**r, "profile": prof, "score": qs,
                    "technical": {k: ti[k] for k in ("ret_1m", "ret_3m", "ret_12m", "rsi14", "vol_1y", "from_high_52w")} if ti else None,
                    "risk_reward": {k: {x: tech["horizons"][k].get(x) for x in ("p10", "p50", "p90", "prob_loss", "label",
                                                                               "return_per_risk", "expected_shortfall_10", "independent_windows")}
                                    for k in tech["horizons"]} if ti else None,
                    "risk": {k: rk.get(k) for k in ("sharpe", "sortino", "calmar", "max_drawdown", "beta", "corr_benchmark",
                                                    "corr_portfolio", "ann_return", "volatility", "years")} if rk.get("available") else None,
                    "horizons": technical.horizon_scores(tech, qs, f.get("valuation") if f.get("available") else None, rk, r),
                    "ratios": f.get("ratios") if f.get("available") else None,
                    "valuation": {k: v for k, v in (f.get("valuation") or {}).items()} if f.get("available") else None,
                    "fund_unit": f.get("unit"), "last_filed": f.get("last_filed"),
                    "sources": (f.get("sources") or []) + ([prof["ir"]] if prof else [])})
    return {"items": out, "benchmark": ctx["benchmark"], "risk_free": ctx["rf"], "risk_years": ctx["years"],
            "risk_note": technical.RISK_NOTE}


@app.post("/api/watchlist")
def add_watch(body: dict = Body(...), s=S):
    t = (body.get("ticker") or "").upper().strip()
    if not t:
        raise HTTPException(400, "Ticker requerido")
    if not db.q1("SELECT 1 FROM instruments WHERE ticker=?", (t,)):
        db.run("INSERT INTO instruments(ticker,name,type,sector,country,currency,yahoo_symbol) VALUES(?,?,?,?,?,?,?)",
               (t, body.get("name"), body.get("type", "stock"), body.get("sector"), body.get("country"), body.get("currency"),
                body.get("yahoo_symbol") or t))
    db.run("INSERT OR IGNORE INTO watchlist(ticker, note) VALUES(?,?)", (t, (body.get("note") or "")[:300]))
    audit.record(s["username"], "seguimiento.alta", {"ticker": t})
    return {"ok": True}


@app.delete("/api/watchlist/{ticker}")
def del_watch(ticker: str, s=S):
    db.run("DELETE FROM watchlist WHERE ticker=?", (ticker.upper(),))
    return {"ok": True}


@app.get("/api/macro")
def get_macro(s=S):
    return {"latest": macro.latest(), "series": {k: macro.history(k)[-120:] for k in macro.SERIES}}

# ------------------------------------------------------------------ estrategia / simulador / riesgo


@app.get("/api/market")
def market_overview(refresh: bool = False, s=S):
    return {**overview.overview(force=refresh), "movers": overview.movers()}


@app.get("/api/market/search")
def market_search(q: str = "", s=S):
    try:
        return {"results": overview.search(q)}
    except Exception as e:
        raise HTTPException(502, f"Búsqueda no disponible: {str(e)[:200]}")


@app.get("/api/market/chart")
def market_chart(symbol: str, period: str = "6m", s=S):
    if not overview.TICKER_RX.match((symbol or "").upper().strip()):
        raise HTTPException(400, "Símbolo no válido")
    if config.OFFLINE:   # el modo demostración y el modo sin conexión no consultan el mercado: no es un error
        return {"available": False, "reason": ("Modo demostración: no se consulta el mercado en vivo." if config.DEMO
                                               else "Modo sin conexión activo: no se descargan gráficos.")}
    try:
        return overview.ohlc(symbol, period)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"No se pudo descargar el gráfico: {e}")


@app.post("/api/market/open")
def market_open(body: dict = Body(...), s=S):
    """Abre la ficha de cualquier valor buscado: lo da de alta y descarga sus datos (no lo añade a investigación)."""
    try:
        t = overview.ensure_instrument(str(body.get("symbol") or ""), body.get("name"), body.get("type"), body.get("sector"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"No se pudieron descargar datos de {body.get('symbol')}: {str(e)[:200]}")
    state.invalidate()
    return {"ticker": t}


@app.post("/api/budget")
def set_budget(body: dict = Body(...), s=S):
    """Registra el presupuesto que el titular destina a invertir. NO mueve dinero: solo lo anota como aportación."""
    if db.get_setting("kill_switch", False):
        raise HTTPException(423, "Parada de emergencia activa.")
    try:
        amount = round(float(body.get("amount_eur")), 2)
    except (TypeError, ValueError):
        raise HTTPException(400, "Importe no válido")
    if not 0 < amount <= 100_000_000:
        raise HTTPException(400, "El importe debe ser mayor que 0")
    try:
        d = finance.valid_date(str(body.get("date") or date.today().isoformat())[:10])
    except ValueError as e:
        raise HTTPException(400, str(e))
    note = (str(body.get("note") or "").strip() or "Presupuesto de inversión")[:300]
    cid = db.run("INSERT INTO cash_movements(date,type,amount_eur,source,note) VALUES(?,'deposit',?,'presupuesto',?)", (d, amount, note))
    prof = db.get_setting("profile", {}) or {}
    prof["budget_eur"] = round(float(prof.get("budget_eur") or 0) + amount, 2)
    db.set_setting("profile", prof)
    audit.record(s["username"], "presupuesto.registrado", {"id": cid, "amount_eur": amount, "date": d})
    state.invalidate()
    return {"id": cid, "budget_eur": prof["budget_eur"], "cash_eur": state.current()["summary"]["cash_eur"]}


@app.get("/api/profile")
def get_profile(s=S):
    return db.get_setting("profile", {})


@app.put("/api/profile")
def put_profile(body: dict = Body(...), s=S):
    allowed = {"budget_eur", "monthly_eur", "horizon_years", "risk_tolerance", "goals", "liquidity_reserve_eur",
               "current_investments", "model", "notes"}
    prof = {k: v for k, v in body.items() if k in allowed}
    db.set_setting("profile", prof)
    audit.record(s["username"], "perfil.actualizado", prof)
    return prof


@app.get("/api/strategy")
def get_strategy(s=S):
    prof = db.get_setting("profile", {})
    return strategy.build(prof or {"budget_eur": 10000, "monthly_eur": 300, "horizon_years": 15})


@app.post("/api/backtest")
def run_backtest(body: dict = Body(...), s=S):
    w = {str(k).upper().strip(): float(v) for k, v in (body.get("weights") or {}).items() if k and v}
    if not 1 <= len(w) <= 15:
        raise HTTPException(400, "Indica entre 1 y 15 activos con su peso")
    fees = None
    if isinstance(body.get("fees"), dict):   # comisiones de esta simulación (si no, las de Ajustes)
        try:
            fees = {k: max(0.0, min(float(v), 1000.0 if k == "fixed_eur" else 0.2))
                    for k, v in body["fees"].items() if k in ("fixed_eur", "pct", "fx_pct", "slippage_pct") and v is not None}
        except (TypeError, ValueError):
            raise HTTPException(400, "Comisiones no válidas")
    bench = str(body.get("benchmark") or "").upper().strip()[:20]
    try:
        return technical.backtest(w, years=max(1, min(int(body.get("years") or 5), 10)),
                                  rebalance="anual" if body.get("rebalance", "anual") == "anual" else "no",
                                  initial=max(100.0, min(float(body.get("initial") or 10000), 1e8)),
                                  dividends=body.get("dividends", True) is not False, costs=body.get("costs", True) is not False,
                                  taxes=body.get("taxes", True) is not False, fees=fees,
                                  benchmark=bench if bench and bench != "AUTO" else "auto")
    except (TypeError, ValueError) as e:
        raise HTTPException(400, str(e))


@app.post("/api/simulate")
def simulate(body: dict = Body(...), s=S):
    keys = ("initial", "monthly", "years", "inflation", "ter", "contribution_fee_pct", "contribution_fee_fixed", "volatility", "returns", "runs")
    p = {k: body.get(k) for k in keys}
    if p.get("runs"):
        p["runs"] = max(100, min(int(p["runs"]), 5000))
    return simulator.scenarios(p)


@app.get("/api/risk")
def get_risk(s=S):
    st = state.current()
    return {**risk.analyze(st), "summary": st["summary"]}


@app.put("/api/risk/limits")
def put_limits(body: dict = Body(...), s=S):
    lim = {k: v for k, v in body.items() if k in risk.DEFAULT_LIMITS and k != "allowed_types"}
    for k, v in lim.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 or (k.endswith("_pct") and v > 1) or v > 1e9:
            raise HTTPException(400, f"Valor no válido para {k}")
    # si el tope del satélite coincide con el de tu perfil no se guarda como fijo: así sigue al perfil si lo cambias
    if lim.get("max_satellite_pct") == coresat.SATELLITE_BY_TOLERANCE[coresat.policy()["tolerance"]]:
        lim.pop("max_satellite_pct")
    db.set_setting("risk_limits", lim)
    audit.record(s["username"], "limites.actualizados", lim)
    return risk.limits()


@app.get("/api/tax")
def get_tax(year: int | None = None, s=S):
    y = year or date.today().year
    st = state.current()
    inc = {int(r["y"]): r["s"] for r in db.q("SELECT substr(date,1,4) y, SUM(amount_eur) s FROM cash_movements "
                                             "WHERE type IN ('dividend','interest') GROUP BY substr(date,1,4)")}
    return risk.tax_report(st["realized"], inc.get(y, 0.0), y, db.q("SELECT * FROM transactions"),
                           income_by_year=inc, prior_losses=db.get_setting("irpf_prior_losses", {}))


@app.put("/api/tax/prior-losses")
def put_prior_losses(body: dict = Body(...), s=S):
    """Pérdidas pendientes de compensar de declaraciones anteriores (año de origen → importe en euros)."""
    this = date.today().year
    clean = {}
    for k, v in body.items():
        if not (isinstance(k, str) and k.isdigit() and this - 1 - risk.CARRY_YEARS <= int(k) < this):
            raise HTTPException(400, f"Año no válido: {k}. Solo cuentan los cuatro ejercicios anteriores.")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not (0 <= v <= 1e9):
            raise HTTPException(400, f"Importe no válido para {k}")
        if v > 0:
            clean[k] = float(v)
    db.set_setting("irpf_prior_losses", clean)
    audit.record(s["username"], "irpf.perdidas_anteriores", clean)
    return clean


@app.get("/api/core-satellite")
def core_satellite(s=S):
    """Reparto núcleo/satélite actual, límites, incumplimientos y núcleo propuesto según el perfil."""
    st = state.current()
    cs = coresat.status(st, state.instruments())
    prof = db.get_setting("profile", {}) or {}
    return {**cs, "plan": coresat.core_plan(prof, cs["total_eur"], cs["policy"]), "profile_set": _profile_complete()}


@app.get("/api/rebalance")
def rebalance(model: str | None = None, s=S):
    return agents.carteras_rebalance(model)

# ------------------------------------------------------------------ órdenes


class OrderIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)
    side: str = Field(pattern="^(buy|sell)$")
    quantity: float = Field(gt=0)
    limit_price: float | None = Field(None, gt=0)
    rationale: str = Field("", max_length=2000)
    risks: str = Field("", max_length=2000)


@app.get("/api/orders")
def get_orders(status: str | None = None, s=S):
    return {"orders": orders.list_orders(status), "broker": get_broker().describe(), "trading": broker_status(), "fees": orders.fee_model(),
            "read_only": db.get_setting("read_only", False), "kill_switch": db.get_setting("kill_switch", False)}


@app.post("/api/orders/preview")
def order_preview(o: OrderIn, s=S):
    orders.guard()
    p = orders.preview(o.ticker, o.side, o.quantity, o.limit_price)
    p["review"] = agents.riesgos_review_order({**p, "ticker": p["ticker"], "side": o.side, "quantity": o.quantity})
    return p


@app.post("/api/orders")
def order_create(o: OrderIn, s=S):
    return orders.create(o.ticker, o.side, o.quantity, o.limit_price, o.rationale, o.risks, "usuario", s["username"])


@app.get("/api/orders/{oid}")
def order_get(oid: int, s=S):
    o = orders.get(oid)
    o["review"] = agents.riesgos_review_order(o)
    return o


@app.post("/api/orders/{oid}/approve")
def order_approve(oid: int, body: dict = Body(...), s=S):
    ok = auth.check_password(s["username"], body.get("password", ""))
    return orders.approve(oid, ok, body.get("phrase", ""), s["username"])


@app.post("/api/orders/{oid}/reject")
def order_reject(oid: int, body: dict = Body(default={}), s=S):
    return orders.reject(oid, body.get("reason", ""), s["username"])


@app.post("/api/orders/{oid}/fill")
def order_fill(oid: int, body: dict = Body(...), s=S):
    try:
        price = float(body["fill_price"]); qty = float(body["fill_quantity"]); fees = float(body.get("fees_eur") or 0)
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Precio, cantidad y comisiones deben ser numéricos.")
    try:
        d = finance.valid_date(body["date"]) if body.get("date") else None
        fxr = float(body["fx_to_eur"]) if body.get("fx_to_eur") not in (None, "") else None
    except (TypeError, ValueError) as e:
        raise HTTPException(400, f"Fecha o tipo de cambio no válidos: {e}")
    if fees < 0 or (fxr is not None and not 0 < fxr < 1e6):
        raise HTTPException(400, "Las comisiones no pueden ser negativas y el tipo de cambio debe ser positivo.")
    return orders.register_fill(oid, price, qty, fees, d, fxr, str(body.get("broker_ref") or ""), s["username"])

# ------------------------------------------------------------------ asistente / informes


@app.get("/api/chat")
def chat_history(s=S):
    return {"messages": db.q("SELECT * FROM chat ORDER BY id DESC LIMIT 60")[::-1], "llm": llm.status()}


@app.post("/api/chat")
def chat(body: dict = Body(...), s=S):
    q = (body.get("message") or "").strip()
    if not q:
        raise HTTPException(400, "Mensaje vacío")
    return assistant.chat(q, body.get("provider"))


@app.delete("/api/chat")
def chat_clear(s=S):
    db.run("DELETE FROM chat")
    return {"ok": True}


@app.get("/api/reports")
def list_reports(s=S):
    return db.q("SELECT id, kind, created_at, title FROM reports ORDER BY id DESC LIMIT 100")


@app.get("/api/reports/{rid}")
def get_report(rid: int, s=S):
    r = db.q1("SELECT * FROM reports WHERE id=?", (rid,))
    if not r:
        raise HTTPException(404, "No existe")
    return r


@app.post("/api/reports")
def make_report(body: dict = Body(default={}), s=S):
    kind = body.get("kind", "diario")
    if kind not in ("diario", "semanal", "mensual"):   # el tipo forma parte del nombre del fichero del informe
        raise HTTPException(400, "Tipo de informe no válido")
    return reports.generate(kind)

# ------------------------------------------------------------------ agentes / tareas / sistema


@app.get("/api/agents")
def list_agents(s=S):
    out = []
    for k, (name, desc) in agents.AGENTS.items():
        last = db.q1("SELECT created_at, kind, uncertainty, data_as_of FROM research WHERE agent=? ORDER BY id DESC LIMIT 1", (k,))
        out.append({"key": k, "name": name, "description": desc, "last": last})
    return {"agents": out, "jobs": scheduler.list_jobs(), "automation": db.get_setting("automation", True),
            "committee": committee.latest(), "claude": {"available": bool(llm.claude_path()), "provider": llm.settings()["provider"]},
            "claude_agents": _claude_team(), "skills": _skills()}


def _frontmatter(path) -> dict:
    try:
        txt = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    if not txt.startswith("---"):
        return {}
    head = txt.split("---", 2)[1]
    out = {}
    for line in head.splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def _claude_team() -> list[dict]:
    d = config.ROOT / ".claude" / "agents"
    return [{"name": fm.get("name", f.stem), "description": fm.get("description", ""), "tools": fm.get("tools", "")}
            for f in sorted(d.glob("*.md")) if (fm := _frontmatter(f))]


def _skills() -> list[dict]:
    d = config.ROOT / ".claude" / "skills"
    return [{"name": fm.get("name", f.parent.name), "description": fm.get("description", "")[:220]}
            for f in sorted(d.glob("*/SKILL.md")) if (fm := _frontmatter(f))]


AGENT_RUN = {"comite": committee.run, "director": lambda: agents.director_cycle(full=True), "investigacion": agents.investigacion_screen,
             "financiero": agents.financiero_refresh, "noticias": agents.noticias_run, "macro": agents.macro_run,
             "carteras": agents.carteras_rebalance, "riesgos": agents.riesgos_run, "operativo": agents.operativo_sync_quotes,
             "auditor": agents.auditor_run}


@app.post("/api/agents/{key}/run")
def run_agent(key: str, s=S):
    if key not in AGENT_RUN:
        raise HTTPException(404, "Agente desconocido")
    if db.get_setting("kill_switch", False):
        raise HTTPException(423, "Parada de emergencia activa.")
    res = AGENT_RUN[key]()
    audit.record(s["username"], "agente.ejecutado", {"agent": key})
    state.invalidate()
    return json.loads(json.dumps(res, default=str))


@app.get("/api/research")
def get_research(agent: str | None = None, ticker: str | None = None, s=S):
    sql, args = "SELECT * FROM research WHERE 1=1", []
    if agent:
        sql += " AND agent=?"; args.append(agent)
    if ticker:
        sql += " AND ticker=?"; args.append(ticker.upper())
    return db.q(sql + " ORDER BY id DESC LIMIT 50", args)


@app.put("/api/jobs/{name}")
def put_job(name: str, body: dict = Body(...), s=S):
    try:
        scheduler.update_job(name, body.get("interval_min"), body.get("enabled"))
    except KeyError:
        raise HTTPException(404, "Tarea desconocida")
    audit.record(s["username"], "tarea.configurada", {"job": name, **body})
    return scheduler.list_jobs()


@app.post("/api/jobs/{name}/run")
def post_job(name: str, s=S):
    if name not in scheduler.JOBS:
        raise HTTPException(404, "Tarea desconocida")
    return scheduler.run_job(name, s["username"])


@app.post("/api/sync")
def sync(body: dict = Body(default={}), s=S):
    if db.get_setting("kill_switch", False):
        raise HTTPException(423, "Parada de emergencia activa.")
    res = agents.director_cycle(full=bool(body.get("full")))
    state.invalidate()
    return res


@app.get("/api/alerts")
def get_alerts(s=S):
    return db.q("SELECT * FROM alerts ORDER BY id DESC LIMIT 200")


@app.post("/api/alerts/{aid}/read")
def read_alert(aid: int, s=S):
    db.run("UPDATE alerts SET read=1 WHERE id=?", (aid,))
    return {"ok": True}


@app.post("/api/alerts/read-all")
def read_all(s=S):
    db.run("UPDATE alerts SET read=1")
    return {"ok": True}


SETTING_KEYS = {"fee_model", "llm", "news_feeds", "automation", "sec_contact", "broker"}


@app.get("/api/settings")
def get_settings(s=S):
    return {"fee_model": orders.fee_model(), "llm": llm.settings(), "news_feeds": news.get_feeds(),
            "automation": db.get_setting("automation", True), "read_only": db.get_setting("read_only", False),
            "kill_switch": db.get_setting("kill_switch", False), "risk_limits": risk.limits(),
            "sec_contact": db.get_setting("sec_contact", ""), "broker": get_broker().describe(),
            "user_agent": config.USER_AGENT, "demo": config.DEMO}


@app.put("/api/settings")
def put_settings(body: dict = Body(...), s=S):
    for k, v in body.items():
        if k not in SETTING_KEYS:
            raise HTTPException(400, f"Ajuste no permitido: {k}")
        if k == "news_feeds":
            if not isinstance(v, list) or not all(isinstance(f, dict) for f in v):
                raise HTTPException(400, "Lista de fuentes no válida")
            for f in v:
                if not str(f.get("url", "")).startswith("https://"):
                    raise HTTPException(400, "Las fuentes deben usar https://")
        if k == "llm":
            v = _clean_llm(v)
        if k in ("fee_model", "automation") and not isinstance(v, dict):
            raise HTTPException(400, f"Valor no válido para {k}")
        if k == "sec_contact" and (not isinstance(v, str) or len(v) > 200 or any(ord(c) < 32 for c in v)):
            raise HTTPException(400, "Contacto no válido")
        if k == "broker" and v != "manual":
            raise HTTPException(400, "Solo está disponible el adaptador manual.")
        db.set_setting(k, v)
        if k == "sec_contact":
            _apply_user_agent()
    audit.record(s["username"], "ajustes.actualizados", {"keys": list(body)})
    return get_settings(s)


def _clean_llm(v: Any) -> dict:
    """Ajustes del asistente: solo las claves conocidas y con valores acotados (acaban en la línea de órdenes de Claude)."""
    if not isinstance(v, dict):
        raise HTTPException(400, "Ajustes del asistente no válidos")
    if v.get("provider") not in (None, "claude_cli", "off"):
        raise HTTPException(400, "Proveedor no válido")
    model = str(v.get("claude_model") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:\[\]-]{0,79}|", model):
        raise HTTPException(400, "Nombre de modelo no válido")
    t = v.get("timeout_s", 240)
    if isinstance(t, bool) or not isinstance(t, (int, float)) or not 10 <= t <= 1800:
        raise HTTPException(400, "El tiempo máximo debe estar entre 10 y 1800 segundos")
    return {"provider": v.get("provider") or "claude_cli", "claude_model": model, "claude_skills": v.get("claude_skills") is True,
            "timeout_s": int(t)}


def _apply_user_agent():
    contact = db.get_setting("sec_contact", "")
    if contact:
        config.USER_AGENT = f"RodrigoInvestmentManagement/1.0 {contact}"


@app.post("/api/safety")
def safety(body: dict = Body(...), s=S):
    """Modo solo lectura y botón de parada de emergencia."""
    if "read_only" in body:
        ro = bool(body["read_only"])
        if not ro and db.get_setting("read_only", False) and not auth.check_password(s["username"], body.get("password", "")):
            raise HTTPException(403, "Para desactivar el modo solo lectura introduce tu contraseña.")
        db.set_setting("read_only", ro)
        audit.record(s["username"], "modo_solo_lectura", {"on": ro})
    if "kill_switch" in body:
        on = bool(body["kill_switch"])
        if not on and not auth.check_password(s["username"], body.get("password", "")):
            raise HTTPException(403, "Para desactivar la parada de emergencia introduce tu contraseña.")
        db.set_setting("kill_switch", on)
        audit.record(s["username"], "parada_emergencia", {"on": on})
        if on:
            alerts.add("alta", "seguridad", "Parada de emergencia activada: órdenes, IA y tareas automáticas detenidas.", None,
                       f"kill-{audit.now_iso()}")
    return {"read_only": db.get_setting("read_only", False), "kill_switch": db.get_setting("kill_switch", False)}


@app.get("/api/system/diagnostics")
def system_diag(s=S):
    return diagnostics.run(network=False)


@app.post("/api/system/diagnostics")
def system_diag_net(s=S):
    return diagnostics.run(network=True)


@app.post("/api/system/backup")
def system_backup(s=S):
    return {"file": backup.create("manual"), "backups": backup.list_backups()}


@app.get("/api/system/backups")
def system_backups(s=S):
    return backup.list_backups()


@app.get("/api/audit")
def get_audit(limit: int = 200, s=S):
    return {"entries": db.q("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (min(limit, 1000),)), "chain": audit.verify_chain()}


@app.get("/api/export")
def export_all(s=S):
    data = {t: db.q(f"SELECT * FROM {t}") for t in ("instruments", "transactions", "cash_movements", "orders", "watchlist", "research", "reports")}
    audit.record(s["username"], "exportacion")
    return JSONResponse(data, headers={"Content-Disposition": "attachment; filename=rim-exportacion.json"})

# ------------------------------------------------------------------ frontend

app.mount("/static", StaticFiles(directory=config.FRONTEND_DIR), name="static")


@app.get("/{path:path}")
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "No encontrado")
    return FileResponse(config.FRONTEND_DIR / "index.html")
