"""Tipos de cambio oficiales del Banco Central Europeo (API SDMX pública, sin clave)."""
from __future__ import annotations

import csv
import io

import logging
import time
from datetime import date, timedelta

from .. import config, db
from .http import get_text

log = logging.getLogger("rim.fx")
_tried: dict[str, float] = {}  # divisa -> último intento de descarga bajo demanda (evita repetir en bucles)

ECB = "https://data-api.ecb.europa.eu/service/data/EXR/D.{ccy}.EUR.SP00.A?format=csvdata&startPeriod={start}"


def refresh(currencies: list[str], start: str = "2000-01-01", from_start: bool = False) -> int:
    n = 0
    for ccy in sorted({c for c in currencies if c and c != "EUR"}):
        last = db.q1("SELECT MAX(date) d FROM fx_rates WHERE currency=?", (ccy,))
        s = start if from_start else ((last and last["d"]) or start)
        txt = get_text(ECB.format(ccy=ccy, start=s))
        with db.tx() as c:
            for row in csv.DictReader(io.StringIO(txt)):
                v = row.get("OBS_VALUE")
                if v:
                    c.execute("INSERT OR REPLACE INTO fx_rates(date,currency,per_eur,source) VALUES(?,?,?,?)",
                              (row["TIME_PERIOD"], ccy, float(v), "BCE"))
                    n += 1
    return n


def latest() -> dict[str, float]:
    rows = db.q("""SELECT f.currency, f.per_eur FROM fx_rates f JOIN
                   (SELECT currency, MAX(date) d FROM fx_rates GROUP BY currency) m
                   ON f.currency=m.currency AND f.date=m.d""")
    out = {r["currency"]: r["per_eur"] for r in rows}
    out["EUR"] = 1.0
    return out


def rate_on(ccy: str, d: str) -> float | None:
    if ccy == "EUR":
        return 1.0
    q = "SELECT per_eur FROM fx_rates WHERE currency=? AND date<=? AND date>=? ORDER BY date DESC LIMIT 1"
    floor = (date.fromisoformat(d[:10]) - timedelta(days=10)).isoformat()
    r = db.q1(q, (ccy, d[:10], floor))
    if r:
        return r["per_eur"]
    # Falta el tipo de ese día: se descarga del BCE bajo demanda (una vez por divisa cada 10 min).
    if not config.OFFLINE and time.time() - _tried.get(ccy, 0) > 600:
        _tried[ccy] = time.time()
        try:
            refresh([ccy], start=min(floor, "2000-01-01"), from_start=True)
        except Exception as e:  # sin red: se devuelve None y quien llama avisa
            log.info("BCE no disponible para %s: %s", ccy, e)
        r = db.q1(q, (ccy, d[:10], floor))
    return r["per_eur"] if r else None
