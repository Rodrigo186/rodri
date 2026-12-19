"""SEC EDGAR: datos XBRL oficiales (companyfacts) y lista de documentos regulatorios (submissions).

La SEC exige un User-Agent identificable con un contacto; configúralo en Ajustes > Fuentes.
"""
from __future__ import annotations

import logging
from datetime import date

from .. import db
from .http import get_json

log = logging.getLogger("rim.sec")

# métrica -> lista de conceptos (us-gaap primero, ifrs-full después)
CONCEPTS = {
    "revenue": ["us-gaap:Revenues", "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
                "us-gaap:SalesRevenueNet", "ifrs-full:Revenue", "ifrs-full:RevenueFromContractsWithCustomers"],
    "gross_profit": ["us-gaap:GrossProfit", "ifrs-full:GrossProfit"],
    "operating_income": ["us-gaap:OperatingIncomeLoss", "ifrs-full:ProfitLossFromOperatingActivities"],
    "net_income": ["us-gaap:NetIncomeLoss", "ifrs-full:ProfitLossAttributableToOwnersOfParent", "ifrs-full:ProfitLoss"],
    "eps_diluted": ["us-gaap:EarningsPerShareDiluted", "ifrs-full:DilutedEarningsLossPerShare"],
    "ocf": ["us-gaap:NetCashProvidedByUsedInOperatingActivities", "ifrs-full:CashFlowsFromUsedInOperatingActivities"],
    "capex": ["us-gaap:PaymentsToAcquirePropertyPlantAndEquipment", "us-gaap:PaymentsToAcquireProductiveAssets",
              "ifrs-full:PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
              "ifrs-full:PurchaseOfPropertyPlantAndEquipment"],
    "total_assets": ["us-gaap:Assets", "ifrs-full:Assets"],
    "total_liabilities": ["us-gaap:Liabilities", "ifrs-full:Liabilities"],
    "equity": ["us-gaap:StockholdersEquity", "ifrs-full:EquityAttributableToOwnersOfParent", "ifrs-full:Equity"],
    "cash": ["us-gaap:CashAndCashEquivalentsAtCarryingValue", "ifrs-full:CashAndCashEquivalents"],
    "long_term_debt": ["us-gaap:LongTermDebtNoncurrent", "us-gaap:LongTermDebt", "ifrs-full:NoncurrentBorrowings",
                       "ifrs-full:LongtermBorrowings"],
    "shares_diluted": ["us-gaap:WeightedAverageNumberOfDilutedSharesOutstanding",
                       "ifrs-full:AdjustedWeightedAverageShares", "ifrs-full:WeightedAverageShares"],
    "dividends_per_share": ["us-gaap:CommonStockDividendsPerShareDeclared", "us-gaap:CommonStockDividendsPerShareCashPaid"],
    "rnd": ["us-gaap:ResearchAndDevelopmentExpense", "ifrs-full:ResearchAndDevelopmentExpense"],
}
DURATION = {"revenue", "gross_profit", "operating_income", "net_income", "eps_diluted", "ocf", "capex",
            "shares_diluted", "dividends_per_share", "rnd"}
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F"}


def cik_for(ticker: str) -> str | None:
    r = db.q1("SELECT cik FROM instruments WHERE ticker=?", (ticker,))
    if r and r["cik"]:
        return r["cik"]
    data = get_json("https://www.sec.gov/files/company_tickers.json")
    for v in data.values():
        if v["ticker"].upper() == ticker.upper():
            cik = str(v["cik_str"]).zfill(10)
            db.run("UPDATE instruments SET cik=? WHERE ticker=?", (cik, ticker))
            return cik
    return None


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def extract_annual(facts: dict, metric: str) -> tuple[list[dict], str | None]:
    """Valores anuales de una métrica (último presentado por cierre de ejercicio).

    Las empresas cambian de etiqueta XBRL con los años (p. ej. Apple pasó de «Revenues» a
    «RevenueFromContractWithCustomerExcludingAssessedTax»), así que se combinan las etiquetas por
    orden de prioridad: cada ejercicio toma el valor de la etiqueta más prioritaria que lo tenga.
    Se usa una sola unidad por métrica (USD si existe; si no, la del ejercicio más reciente).
    """
    per_unit: dict[str, dict[str, tuple[dict, str]]] = {}
    for concept in CONCEPTS[metric]:
        ns, name = concept.split(":")
        node = facts.get("facts", {}).get(ns, {}).get(name)
        if not node:
            continue
        for unit, vals in node.get("units", {}).items():
            best: dict[str, dict] = {}
            for v in vals:
                if v.get("form") not in ANNUAL_FORMS or v.get("fp") not in ("FY", None):
                    continue
                if metric in DURATION:
                    if not v.get("start") or not (340 <= _days(v["start"], v["end"]) <= 380):
                        continue
                prev = best.get(v["end"])
                if prev is None or v.get("filed", "") > prev.get("filed", ""):
                    best[v["end"]] = v
            slot = per_unit.setdefault(unit, {})
            for end, v in best.items():
                slot.setdefault(end, (v, concept))
    per_unit = {u: d for u, d in per_unit.items() if d}
    if not per_unit:
        return [], None
    usd = [u for u in per_unit if u.upper().startswith("USD")]
    unit = usd[0] if usd else max(per_unit, key=lambda u: max(per_unit[u]))
    rows = [{"period_end": k, "value": float(v["val"]), "fy": v.get("fy"), "form": v.get("form"),
             "filed": v.get("filed"), "unit": unit, "concept": c}
            for k, (v, c) in sorted(per_unit[unit].items())]
    return rows, unit


def refresh_fundamentals(ticker: str) -> dict:
    cik = cik_for(ticker)
    if not cik:
        return {"ticker": ticker, "ok": False, "reason": "No está registrado en SEC EDGAR (no cotiza en EE. UU.)"}
    facts = get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
    stored = 0
    with db.tx() as c:
        for metric in CONCEPTS:
            rows, unit = extract_annual(facts, metric)
            for r in rows:
                c.execute("""INSERT OR REPLACE INTO fundamentals(ticker,metric,period_end,fy,fp,form,value,unit,source,filed)
                             VALUES(?,?,?,?,?,?,?,?,?,?)""",
                          (ticker, metric, r["period_end"], r["fy"], "FY", r["form"], r["value"], r["unit"],
                           f"SEC EDGAR {r['concept']}", r["filed"]))
                stored += 1
    try:
        refresh_filings(ticker, cik)
    except Exception as e:
        log.info("Filings no disponibles %s: %s", ticker, e)
    name = facts.get("entityName")
    if name:
        db.run("UPDATE instruments SET name=COALESCE(name,?) WHERE ticker=?", (name, ticker))
    return {"ticker": ticker, "ok": True, "values": stored, "entity": name}


def refresh_filings(ticker: str, cik: str) -> int:
    sub = get_json(f"https://data.sec.gov/submissions/CIK{cik}.json")
    rec = sub.get("filings", {}).get("recent", {})
    n = 0
    wanted = {"10-K", "10-Q", "20-F", "6-K", "8-K", "40-F", "DEF 14A"}
    with db.tx() as c:
        for i, form in enumerate(rec.get("form", [])[:200]):
            if form not in wanted:
                continue
            acc = rec["accessionNumber"][i].replace("-", "")
            doc = rec["primaryDocument"][i]
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{doc}"
            c.execute("INSERT OR IGNORE INTO filings(ticker,form,filed,period,url,description) VALUES(?,?,?,?,?,?)",
                      (ticker, form, rec["filingDate"][i], rec.get("reportDate", [""] * 999)[i],
                       url, rec.get("primaryDocDescription", [""] * 999)[i]))
            n += 1
    return n
