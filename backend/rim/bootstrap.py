"""Alta inicial del universo de investigación (sin cifras inventadas)."""
from __future__ import annotations

from . import db
from .research_seed import SEED_DATE, SEED_NOTE, UNIVERSE


def seed_universe(add_to_watchlist: bool = True) -> int:
    n = 0
    for u in UNIVERSE:
        db.run("""INSERT INTO instruments(ticker,name,type,sector,industry,country,currency,yahoo_symbol,isin,ter,description,updated_at)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ticker) DO UPDATE SET
                  name=COALESCE(instruments.name,excluded.name), type=COALESCE(excluded.type,instruments.type),
                  sector=COALESCE(instruments.sector,excluded.sector), industry=COALESCE(instruments.industry,excluded.industry),
                  country=COALESCE(instruments.country,excluded.country), yahoo_symbol=COALESCE(instruments.yahoo_symbol,excluded.yahoo_symbol),
                  isin=COALESCE(instruments.isin,excluded.isin), ter=COALESCE(instruments.ter,excluded.ter),
                  description=COALESCE(instruments.description,excluded.description)""",
               (u["ticker"], u["name"], u.get("type", "stock"), u["sector"], u["industry"], u["country"], u["currency"],
                u.get("yahoo") or u["ticker"], u.get("isin"), u.get("ter"), u["description"], SEED_DATE))
        if add_to_watchlist:
            n += db.run("INSERT OR IGNORE INTO watchlist(ticker, note) VALUES(?,?)", (u["ticker"], "Universo inicial"))
    return n


def profile_of(ticker: str) -> dict | None:
    u = next((x for x in UNIVERSE if x["ticker"] == ticker), None)
    if not u:
        return None
    return {**u, "seed_note": SEED_NOTE, "seed_date": SEED_DATE}
