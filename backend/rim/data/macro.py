"""Indicadores macroeconómicos oficiales: FRED (Reserva Federal de St. Louis) y BCE. Sin claves."""
from __future__ import annotations

import csv
import io

from .. import db
from .http import get_text

SERIES = {
    # id interno: (fuente, código, descripción, unidad)
    "US_CPI_YOY": ("fred", "CPIAUCSL", "Inflación EE. UU. (IPC, interanual)", "%"),
    "US_FEDFUNDS": ("fred", "FEDFUNDS", "Tipo de interés oficial Fed (efectivo)", "%"),
    "US_10Y": ("fred", "DGS10", "Bono EE. UU. 10 años", "%"),
    "US_UNRATE": ("fred", "UNRATE", "Tasa de paro EE. UU.", "%"),
    "US_GDP_QOQ": ("fred", "A191RL1Q225SBEA", "PIB real EE. UU. (trimestral anualizado)", "%"),
    "EA_HICP": ("ecb", "ICP/M.U2.N.000000.4.ANR", "Inflación zona euro (IAPC, interanual)", "%"),
    "ES_HICP": ("ecb", "ICP/M.ES.N.000000.4.ANR", "Inflación España (IAPC, interanual)", "%"),
    "ECB_DFR": ("ecb", "FM/B.U2.EUR.4F.KR.DFR.LEV", "Facilidad de depósito BCE", "%"),
}


def _fred(code: str, start: str) -> list[tuple[str, float]]:
    txt = get_text(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}&cosd={start}")
    out = []
    for row in csv.reader(io.StringIO(txt)):
        if len(row) == 2 and row[1] not in ("", ".", code) and row[0][:1].isdigit():
            out.append((row[0], float(row[1])))
    return out


def _ecb(code: str, start: str) -> list[tuple[str, float]]:
    flow, key = code.split("/", 1)
    txt = get_text(f"https://data-api.ecb.europa.eu/service/data/{flow}/{key}?format=csvdata&startPeriod={start[:7]}")
    out = []
    for row in csv.DictReader(io.StringIO(txt)):
        if row.get("OBS_VALUE"):
            d = row["TIME_PERIOD"]
            out.append((d + "-01" if len(d) == 7 else d, float(row["OBS_VALUE"])))
    return out


def refresh(start: str = "2015-01-01") -> dict:
    res = {}
    for sid, (src, code, _, _) in SERIES.items():
        try:
            pts = _fred(code, start) if src == "fred" else _ecb(code, start)
            if sid == "US_CPI_YOY":  # índice -> variación interanual
                pts = [(pts[i][0], (pts[i][1] / pts[i - 12][1] - 1) * 100) for i in range(12, len(pts))]
            with db.tx() as c:
                for d, v in pts:
                    c.execute("INSERT OR REPLACE INTO macro(series,date,value,source) VALUES(?,?,?,?)",
                              (sid, d, v, "FRED" if src == "fred" else "BCE"))
            res[sid] = len(pts)
        except Exception as e:
            res[sid] = f"error: {e}"
    return res


def latest() -> list[dict]:
    out = []
    for sid, (src, code, desc, unit) in SERIES.items():
        rows = db.q("SELECT date, value FROM macro WHERE series=? ORDER BY date DESC LIMIT 13", (sid,))
        if rows:
            prev = rows[1]["value"] if len(rows) > 1 else None
            out.append({"id": sid, "name": desc, "unit": unit, "date": rows[0]["date"], "value": rows[0]["value"],
                        "prev": prev, "source": "FRED" if src == "fred" else "BCE", "code": code})
        else:
            out.append({"id": sid, "name": desc, "unit": unit, "date": None, "value": None, "source": src, "code": code})
    return out


def history(sid: str) -> list[dict]:
    return db.q("SELECT date, value FROM macro WHERE series=? ORDER BY date", (sid,))
