"""Visión general del mercado (índices, sectores, divisas, tipos y materias primas) y buscador de valores.

Fuente: Yahoo Finance (API pública no oficial, endpoints «spark» y «search»). Una petición agrupada por bloque y
caché de 5 minutos para respetar los límites. Los datos pueden ir con retraso (~15 min según mercado).
"""
from __future__ import annotations

import re
import time
from urllib.parse import quote

from .. import config, db
from ..audit import now_iso
from .http import get_json

GROUPS = {
    "indices": ("Índices", [
        ("^GSPC", "S&P 500", "EE. UU."), ("^NDX", "Nasdaq 100", "EE. UU."), ("^DJI", "Dow Jones", "EE. UU."),
        ("^RUT", "Russell 2000", "EE. UU."), ("^VIX", "VIX (volatilidad)", "EE. UU."), ("^IBEX", "IBEX 35", "España"),
        ("^STOXX50E", "Euro Stoxx 50", "Eurozona"), ("^GDAXI", "DAX", "Alemania"), ("^FCHI", "CAC 40", "Francia"),
        ("^FTSE", "FTSE 100", "Reino Unido"), ("^N225", "Nikkei 225", "Japón"), ("^HSI", "Hang Seng", "Hong Kong"),
    ]),
    "sectores": ("Sectores (EE. UU., ETF SPDR)", [
        ("XLK", "Tecnología", ""), ("SMH", "Semiconductores", ""), ("XLC", "Comunicaciones", ""),
        ("XLY", "Consumo discrecional", ""), ("XLP", "Consumo básico", ""), ("XLF", "Financiero", ""),
        ("XLV", "Salud", ""), ("XLI", "Industria", ""), ("XLE", "Energía", ""), ("XLB", "Materiales", ""),
        ("XLU", "Utilities", ""), ("XLRE", "Inmobiliario", ""),
    ]),
    "macro": ("Divisas, tipos y materias primas", [
        ("EURUSD=X", "EUR/USD", "divisa"), ("EURGBP=X", "EUR/GBP", "divisa"), ("EURCHF=X", "EUR/CHF", "divisa"),
        ("EURJPY=X", "EUR/JPY", "divisa"), ("^TNX", "Bono EE. UU. 10 años (%)", "tipo"), ("GC=F", "Oro", "materia prima"),
        ("SI=F", "Plata", "materia prima"), ("CL=F", "Petróleo WTI", "materia prima"), ("BZ=F", "Petróleo Brent", "materia prima"),
        ("NG=F", "Gas natural", "materia prima"), ("HG=F", "Cobre", "materia prima"),
    ]),
    "espana": ("Bolsa española (IBEX)", [
        ("SAN.MC", "Banco Santander", "España"), ("BBVA.MC", "BBVA", "España"), ("CABK.MC", "CaixaBank", "España"),
        ("ITX.MC", "Inditex", "España"), ("IBE.MC", "Iberdrola", "España"), ("TEF.MC", "Telefónica", "España"),
        ("REP.MC", "Repsol", "España"), ("AMS.MC", "Amadeus", "España"), ("FER.MC", "Ferrovial", "España"),
        ("AENA.MC", "Aena", "España"), ("ACS.MC", "ACS", "España"), ("ELE.MC", "Endesa", "España"),
        ("SAB.MC", "Banco Sabadell", "España"), ("IAG.MC", "IAG", "España"), ("CLNX.MC", "Cellnex", "España"),
        ("GRF.MC", "Grifols", "España"),
    ]),
    "eeuu": ("Grandes de EE. UU.", [
        ("AAPL", "Apple", "EE. UU."), ("MSFT", "Microsoft", "EE. UU."), ("NVDA", "NVIDIA", "EE. UU."),
        ("AMZN", "Amazon", "EE. UU."), ("GOOGL", "Alphabet", "EE. UU."), ("META", "Meta Platforms", "EE. UU."),
        ("TSLA", "Tesla", "EE. UU."), ("AVGO", "Broadcom", "EE. UU."), ("BRK-B", "Berkshire Hathaway", "EE. UU."),
        ("JPM", "JPMorgan Chase", "EE. UU."), ("LLY", "Eli Lilly", "EE. UU."), ("V", "Visa", "EE. UU."),
        ("NFLX", "Netflix", "EE. UU."), ("COST", "Costco", "EE. UU."), ("AMD", "AMD", "EE. UU."), ("PLTR", "Palantir", "EE. UU."),
    ]),
    "europa": ("Grandes de Europa", [
        ("ASML.AS", "ASML", "Países Bajos"), ("SAP.DE", "SAP", "Alemania"), ("MC.PA", "LVMH", "Francia"),
        ("NOVO-B.CO", "Novo Nordisk", "Dinamarca"), ("NESN.SW", "Nestlé", "Suiza"), ("NOVN.SW", "Novartis", "Suiza"),
        ("SIE.DE", "Siemens", "Alemania"), ("TTE.PA", "TotalEnergies", "Francia"), ("AIR.PA", "Airbus", "Francia"),
        ("SU.PA", "Schneider Electric", "Francia"), ("ALV.DE", "Allianz", "Alemania"), ("AZN.L", "AstraZeneca", "Reino Unido"),
        ("SHEL.L", "Shell", "Reino Unido"), ("RMS.PA", "Hermès", "Francia"), ("ENEL.MI", "Enel", "Italia"), ("RACE.MI", "Ferrari", "Italia"),
    ]),
    "etf": ("ETF populares", [
        ("SPY", "S&P 500 (SPY)", "EE. UU."), ("QQQ", "Nasdaq 100 (QQQ)", "EE. UU."), ("VWCE.DE", "FTSE All-World (VWCE)", "Mundial"),
        ("IWDA.AS", "MSCI World (IWDA)", "Mundial"), ("EUNL.DE", "MSCI World (EUNL)", "Mundial"), ("CSPX.L", "S&P 500 acum. (CSPX)", "EE. UU."),
        ("EXS1.DE", "DAX (EXS1)", "Alemania"), ("IEMA.L", "Emergentes (IEMA)", "Emergentes"), ("GLD", "Oro (GLD)", "Materia prima"),
        ("TLT", "Bonos EE. UU. 20+ (TLT)", "Renta fija"),
    ]),
    "cripto": ("Criptomonedas (en euros)", [
        ("BTC-EUR", "Bitcoin", "cripto"), ("ETH-EUR", "Ethereum", "cripto"), ("SOL-EUR", "Solana", "cripto"),
        ("XRP-EUR", "XRP", "cripto"), ("BNB-EUR", "BNB", "cripto"), ("ADA-EUR", "Cardano", "cripto"),
    ]),
}
# Pestañas de la lista de mercados (estilo terminal): clave -> grupos
TABS = [("indices", "Índices"), ("espana", "España"), ("eeuu", "EE. UU."), ("europa", "Europa"), ("etf", "ETF"),
        ("sectores", "Sectores"), ("macro", "Divisas y materias primas"), ("cripto", "Cripto")]
_cache: dict = {"ts": 0.0, "data": None}
TTL = 300
TICKER_RX = re.compile(r"^[A-Z0-9^][A-Z0-9.\-=^]{0,19}$")


def _spark(symbols: list[str]) -> dict[str, dict]:
    url = ("https://query1.finance.yahoo.com/v7/finance/spark?symbols=" + ",".join(quote(s, safe="") for s in symbols)
           + "&range=1mo&interval=1d")
    out = {}
    for r in (get_json(url).get("spark") or {}).get("result") or []:
        resp = (r.get("response") or [{}])[0]
        m = resp.get("meta") or {}
        closes = [c for c in (((resp.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []) if c is not None]
        price = m.get("regularMarketPrice")
        base = m.get("chartPreviousClose")
        out[r.get("symbol")] = {
            "price": price, "currency": m.get("currency"),
            "day_pct": (m["regularMarketChangePercent"] / 100) if m.get("regularMarketChangePercent") is not None else None,
            "month_pct": (price / base - 1) if price and base else None,
            "high_52w": m.get("fiftyTwoWeekHigh"), "low_52w": m.get("fiftyTwoWeekLow"),
            "time": m.get("regularMarketTime"), "spark": closes[-23:],
        }
    return out


def overview(force: bool = False) -> dict:
    """Panorama del mercado. Sin conexión devuelve la última copia guardada (indicándolo)."""
    if not force and _cache["data"] and time.time() - _cache["ts"] < TTL:
        return _cache["data"]
    groups, errors = [], []
    from concurrent.futures import ThreadPoolExecutor

    def fetch(item):
        title, items = item
        try:
            return _spark([s for s, _, _ in items]), None
        except Exception as e:
            return {}, f"{title}: {e}"
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(fetch, GROUPS.values()))
    for (key, (title, items)), (q, err) in zip(GROUPS.items(), results):
        if err:
            errors.append(err)
        groups.append({"key": key, "title": title,
                       "items": [{"symbol": s, "name": n, "region": reg, **q.get(s, {})} for s, n, reg in items]})
    ok = any(i.get("price") is not None for g in groups for i in g["items"])
    if ok:
        data = {"groups": groups, "tabs": TABS, "ts": now_iso(), "source": "Yahoo Finance", "live": True, "errors": errors}
        _cache.update(ts=time.time(), data=data)
        db.set_setting("market_overview_cache", data)
        return data
    saved = db.get_setting("market_overview_cache")
    if saved:
        return {"tabs": TABS, **saved, "live": False, "errors": errors or ["Sin conexión"]}
    return {"groups": groups, "tabs": TABS, "ts": None, "source": "Yahoo Finance", "live": False,
            "errors": errors or ["Sin datos"], "offline": config.OFFLINE}


def movers() -> dict:
    """Mayores subidas y bajadas del día dentro de tu universo (cartera + investigación), con cotizaciones guardadas."""
    rows = db.q("""SELECT q.ticker, i.name, i.type, i.sector, q.price, q.prev_close, q.currency, q.ts FROM quotes q
                   JOIN instruments i USING(ticker) WHERE q.prev_close > 0 AND q.price > 0""")
    for r in rows:
        r["day_pct"] = r["price"] / r["prev_close"] - 1
    rows.sort(key=lambda r: r["day_pct"])
    return {"gainers": [r for r in rows[::-1] if r["day_pct"] > 0][:6], "losers": [r for r in rows if r["day_pct"] < 0][:6],
            "count": len(rows)}


def search(q: str) -> list[dict]:
    q = (q or "").strip()[:60]
    if len(q) < 1:
        return []
    d = get_json("https://query1.finance.yahoo.com/v1/finance/search?q=" + quote(q) + "&quotesCount=12&newsCount=0&listsCount=0")
    out = []
    # Prioriza las bolsas principales (cotización de referencia) frente a mercados secundarios
    main = ("MCE", "NYQ", "NMS", "NGM", "NCM", "NAS", "NYS", "PCX", "BTS", "GER", "PAR", "AMS", "MIL", "LSE", "EBS", "VTX", "CPH", "STO", "HEL", "BRU", "LIS", "OSL")
    quotes = sorted(d.get("quotes") or [], key=lambda x: (x.get("exchange") not in main, -(x.get("score") or 0)))
    for x in quotes:
        if x.get("quoteType") not in ("EQUITY", "ETF", "MUTUALFUND", "INDEX"):
            continue
        sym = str(x.get("symbol", "")).upper()
        if not TICKER_RX.match(sym):
            continue
        out.append({"symbol": sym, "name": x.get("longname") or x.get("shortname") or sym,
                    "type": {"EQUITY": "stock", "ETF": "etf", "MUTUALFUND": "fund", "INDEX": "index"}[x["quoteType"]],
                    "exchange": x.get("exchDisp") or x.get("exchange"),
                    "sector": SECTOR_ES.get(x.get("sectorDisp") or x.get("sector") or "", x.get("sectorDisp") or x.get("sector")),
                    "industry": x.get("industryDisp") or x.get("industry")})
    return out


SECTOR_ES = {"Technology": "Tecnología", "Healthcare": "Salud", "Financial Services": "Financiero",
             "Consumer Cyclical": "Consumo discrecional", "Consumer Defensive": "Consumo básico", "Energy": "Energía",
             "Industrials": "Industria", "Basic Materials": "Materiales", "Utilities": "Utilities",
             "Real Estate": "Inmobiliario", "Communication Services": "Comunicaciones"}


def ensure_instrument(symbol: str, name: str | None = None, typ: str | None = None, sector: str | None = None) -> str:
    """Da de alta un valor buscado (sin añadirlo a investigación) y descarga su cotización e históricos."""
    from . import market
    t = symbol.upper().strip()
    if not TICKER_RX.match(t):
        raise ValueError("Símbolo no válido")
    if not db.q1("SELECT 1 FROM instruments WHERE ticker=?", (t,)):
        db.run("INSERT INTO instruments(ticker,name,type,sector,yahoo_symbol) VALUES(?,?,?,?,?)",
               (t, (name or t)[:120], typ if typ in ("stock", "etf", "fund", "index") else "stock",
                SECTOR_ES.get(sector or "", sector), t))
    market.refresh_quote(t, cross_check=False)
    if not db.q1("SELECT 1 FROM prices WHERE ticker=? LIMIT 1", (t,)):
        market.refresh_history(t, "max")
    return t


# ------------------------------------------------------------------ gráfico de velas (estilo terminal)
CHART_RANGES = {"1d": ("1d", "5m"), "5d": ("5d", "15m"), "1m": ("1mo", "1h"), "3m": ("3mo", "1d"), "6m": ("6mo", "1d"),
                "ytd": ("ytd", "1d"), "1y": ("1y", "1d"), "5y": ("5y", "1wk"), "max": ("max", "1mo")}
_ohlc_cache: dict = {}


def ohlc(symbol: str, period: str = "6m") -> dict:
    """Velas OHLC + volumen de cualquier símbolo de Yahoo (índice, acción, ETF, divisa, materia prima, cripto)."""
    sym = (symbol or "").upper().strip()
    if not TICKER_RX.match(sym):
        raise ValueError("Símbolo no válido")
    rng, itv = CHART_RANGES.get(period, CHART_RANGES["6m"])
    key = (sym, period)
    ttl = 60 if period in ("1d", "5d") else 900
    hit = _ohlc_cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(sym, safe='')}?range={rng}&interval={itv}"
           "&includePrePost=false")
    d = get_json(url)
    res = (d.get("chart") or {}).get("result")
    if not res:
        raise ValueError(f"Yahoo no tiene datos para {sym}")
    r = res[0]
    m = r.get("meta") or {}
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    candles = []
    for i, ts in enumerate(r.get("timestamp") or []):
        o, h, lo, c = (q.get(k, [None])[i] if i < len(q.get(k) or []) else None for k in ("open", "high", "low", "close"))
        if None in (o, h, lo, c):
            continue
        v = (q.get("volume") or [None] * (i + 1))[i] if i < len(q.get("volume") or []) else None
        candles.append([ts * 1000, round(o, 6), round(c, 6), round(lo, 6), round(h, 6), v or 0])
    price = m.get("regularMarketPrice") or (candles[-1][2] if candles else None)
    # Variación del periodo: en 1 día, frente al cierre anterior; en el resto, frente a la apertura de la primera vela.
    prev = (m.get("previousClose") or m.get("chartPreviousClose")) if period == "1d" else (candles[0][1] if candles else None)
    out = {"symbol": sym, "name": m.get("longName") or m.get("shortName") or sym, "currency": m.get("currency"),
           "exchange": m.get("fullExchangeName"), "type": m.get("instrumentType"), "period": period, "interval": itv,
           "price": price, "period_change_pct": (price / prev - 1) if price and prev else None,
           "high_52w": m.get("fiftyTwoWeekHigh"), "low_52w": m.get("fiftyTwoWeekLow"),
           "market_time": m.get("regularMarketTime"), "candles": candles, "source": "Yahoo Finance", "ts": now_iso()}
    _ohlc_cache[key] = (time.time(), out)
    if len(_ohlc_cache) > 200:
        _ohlc_cache.pop(next(iter(_ohlc_cache)))
    return out
