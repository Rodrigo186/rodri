"""Monitor de noticias por RSS/Atom (fuentes configurables).

Todo el texto externo se sanea y se trata como DATO. El impacto es una estimación automática por
palabras clave, marcada como tal: nunca se presenta como hecho confirmado.
"""
from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

from .. import db
from ..security import clean_external_text, looks_like_injection, safe_url
from .http import get

log = logging.getLogger("rim.news")

CATEGORIES = {
    "mis-inversiones": "Mis inversiones",
    "investigando": "Empresas en investigación",
    "tecnologia": "Tecnología",
    "ia": "Inteligencia artificial",
    "economia": "Economía mundial",
    "mercados": "Mercados financieros",
    "oficial": "Comunicados oficiales y regulatorios",
}

DEFAULT_FEEDS = [
    {"name": "Reserva Federal (comunicados)", "url": "https://www.federalreserve.gov/feeds/press_all.xml", "category": "economia", "official": True},
    {"name": "Banco Central Europeo (prensa)", "url": "https://www.ecb.europa.eu/rss/press.html", "category": "economia", "official": True},
    {"name": "SEC (comunicados de prensa)", "url": "https://www.sec.gov/news/pressreleases.rss", "category": "oficial", "official": True},
    {"name": "CNBC Markets", "url": "https://www.cnbc.com/id/15839069/device/rss/rss.html", "category": "mercados"},
    {"name": "Expansión Mercados", "url": "https://e00-expansion.uecdn.es/rss/mercados.xml", "category": "mercados"},
    {"name": "Ars Technica", "url": "https://feeds.arstechnica.com/arstechnica/technology-lab", "category": "tecnologia"},
    {"name": "MIT Technology Review IA", "url": "https://www.technologyreview.com/topic/artificial-intelligence/feed", "category": "ia"},
    {"name": "Google News · Economía mundial", "url": "https://news.google.com/rss/search?q=econom%C3%ADa+mundial+bancos+centrales&hl=es&gl=ES&ceid=ES:es", "category": "economia"},
    {"name": "Google News · Inteligencia artificial", "url": "https://news.google.com/rss/search?q=inteligencia+artificial+empresas&hl=es&gl=ES&ceid=ES:es", "category": "ia"},
]

KW = {
    "ia": r"\b(ai|a\.i\.|artificial intelligence|inteligencia artificial|ia generativa|llm|machine learning|gpu|chatbot|openai|anthropic|gemini)\b",
    "tecnologia": r"\b(chip|semiconductor|software|cloud|nube|smartphone|iphone|data ?center|centro de datos|ciberseguridad|cybersecurity|tech|tecnol)",
    "economia": r"\b(inflaci|inflation|tipos de inter|interest rate|bce|ecb|fed\b|federal reserve|pib|gdp|recesi|recession|empleo|unemployment|aranceles|tariff)",
    "mercados": r"\b(bolsa|stocks?|s&p|nasdaq|ibex|dow|mercados?|markets?|bonos?|bonds?|yields?|rentabilidad del bono)",
}
POS = r"\b(beats?|tops estimates|record|raises? (guidance|outlook|forecast)|upgrade[sd]?|supera|récord|eleva (sus )?previsiones|mejora|approval|aprobaci|buyback|recompra)"
NEG = r"\b(miss(es|ed)?|cuts? (guidance|outlook|forecast)|downgrade[sd]?|lawsuit|demanda|investigation|investigaci|probe|recall|fine[sd]?|multa|antitrust|antimonopolio|ban\b|prohib|layoffs?|despidos|warning|profit warning|rebaja|plunge|desploma|ca[ií]da)"


def get_feeds() -> list[dict]:
    return db.get_setting("news_feeds", DEFAULT_FEEDS)


def _txt(el, *names):
    for n in names:
        x = el.find(n)
        if x is not None:
            if x.text and x.text.strip():
                return x.text
            if x.get("href"):
                return x.get("href")
    return None


def parse_feed(raw: bytes) -> list[dict]:
    root = ET.fromstring(raw)
    items = []
    atom = "{http://www.w3.org/2005/Atom}"
    nodes = root.findall(".//item") or root.findall(f".//{atom}entry")
    for it in nodes[:60]:
        title = _txt(it, "title", f"{atom}title")
        link = _txt(it, "link", f"{atom}link")
        if link is None:
            le = it.find(f"{atom}link")
            link = le.get("href") if le is not None else None
        desc = _txt(it, "description", f"{atom}summary", f"{atom}content")
        pub = _txt(it, "pubDate", f"{atom}updated", f"{atom}published", "{http://purl.org/dc/elements/1.1/}date")
        src = _txt(it, "source")
        items.append({"title": title, "link": link, "summary": desc, "published": pub, "source": src})
    return items


def _parse_date(s: str | None) -> str | None:
    if not s:
        return None
    try:
        return parsedate_to_datetime(s).astimezone(timezone.utc).isoformat()
    except Exception:
        pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
    except Exception:
        return None


def _entity_patterns() -> dict[str, re.Pattern]:
    """Patrones de búsqueda por empresa (ticker + nombre corto) para cartera y lista de seguimiento."""
    pats = {}
    rows = db.q("""SELECT i.ticker, i.name FROM instruments i WHERE i.ticker IN
                   (SELECT DISTINCT ticker FROM transactions UNION SELECT ticker FROM watchlist)""")
    for r in rows:
        # El ticker se busca en MAYÚSCULAS exactas («SAN» no es «San Francisco»); el nombre, sin distinguir mayúsculas.
        terms = [re.escape(r["ticker"].split(".")[0].upper())]
        if r["name"]:
            short = re.sub(r"\b(inc|corp(oration)?|co|ltd|plc|n\.?v\.?|s\.?a\.?|holdings?|class [a-c]|ucits|etf|the)\b\.?", "",
                           r["name"], flags=re.I).strip(" ,.-")
            short = short.split(",")[0].strip()
            if len(short) >= 3 and short.upper() != terms[0]:
                terms.append("(?i:" + re.escape(short) + ")")
        pats[r["ticker"]] = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(terms) + r")(?![A-Za-z0-9])")
    return pats


def classify(title: str, summary: str, base_cat: str, held: set[str], watch: set[str],
             pats: dict[str, re.Pattern]) -> tuple[list[str], list[str], str, str]:
    text = f"{title} {summary}"
    cats = {base_cat} if base_cat else set()
    for c, rx in KW.items():
        if re.search(rx, text, re.I):
            cats.add(c)
    tickers = [tk for tk, p in pats.items() if p.search(title) or p.search(summary[:600])]
    if any(t in held for t in tickers):
        cats.add("mis-inversiones")
    if any(t in watch for t in tickers):
        cats.add("investigando")
    pos = len(re.findall(POS, text, re.I))
    neg = len(re.findall(NEG, text, re.I))
    if pos > neg:
        impact = "posible positivo"
    elif neg > pos:
        impact = "posible negativo"
    else:
        impact = "incierto"
    note = ("Estimación automática por palabras clave sobre el titular y el resumen; no es un hecho confirmado "
            "ni una recomendación.")
    return sorted(cats), tickers, impact, note


# Formularios SEC de poco interés para el inversor a largo plazo (operaciones de directivos, avisos de venta...)
SEC_NOISE_FORMS = ("3 ", "4 ", "5 ", "3/A", "4/A", "5/A", "144", "SC 13G", "SCHEDULE 13G", "424B", "FWP", "S-8", "11-K")


def company_feeds() -> list[dict]:
    """Feeds por empresa: Yahoo Finance por ticker y documentos oficiales SEC (Atom) cuando hay CIK."""
    rows = db.q("""SELECT ticker, name, yahoo_symbol, cik FROM instruments WHERE ticker IN
                   (SELECT DISTINCT ticker FROM transactions UNION SELECT ticker FROM watchlist)""")
    out = []
    for r in rows:
        sym = r["yahoo_symbol"] or r["ticker"]
        out.append({"name": f"Yahoo Finance · {r['ticker']}", "category": "", "ticker": r["ticker"],
                    "url": f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote_plus(sym)}&region=US&lang=en-US"})
        if r["cik"]:
            out.append({"name": f"SEC EDGAR · {r['ticker']}", "category": "oficial", "official": True, "ticker": r["ticker"],
                        "skip_forms": SEC_NOISE_FORMS,
                        "url": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={r['cik']}&type=&dateb=&owner=include&count=20&output=atom"})
    return out


def _with_feed_ticker(cats: list[str], tks: list[str], ticker: str | None, held: set[str], watch: set[str]):
    """Las noticias de un feed por empresa se asocian siempre a esa empresa."""
    if not ticker:
        return cats, tks
    tks = tks if ticker in tks else [ticker, *tks]
    c = set(cats)
    if ticker in held:
        c.add("mis-inversiones")
    if ticker in watch:
        c.add("investigando")
    return sorted(c), tks


def _feed_ticker(feed_name: str | None) -> str | None:
    if feed_name and " · " in feed_name and feed_name.split(" · ")[0] in ("Yahoo Finance", "SEC EDGAR"):
        return feed_name.split(" · ", 1)[1]
    return None


def refresh(include_company_feeds: bool = True) -> dict:
    feeds = [f for f in get_feeds() if f.get("enabled", True)]
    if include_company_feeds:
        feeds += company_feeds()
    held = {r["ticker"] for r in db.q("SELECT DISTINCT ticker FROM transactions")}
    watch = {r["ticker"] for r in db.q("SELECT ticker FROM watchlist")}
    pats = _entity_patterns()
    report = {"feeds": [], "new": 0, "flagged": 0}
    for f in feeds:
        try:
            items = parse_feed(get(f["url"], timeout=15, retries=1))
        except Exception as e:
            report["feeds"].append({"name": f["name"], "ok": False, "error": str(e)[:200]})
            continue
        new = 0
        for it in items:
            url = safe_url(it["link"])
            title = clean_external_text(it["title"], 300)
            if not url or not title:
                continue
            if f.get("skip_forms") and title.upper().startswith(tuple(s.upper() for s in f["skip_forms"])):
                continue
            summary = clean_external_text(it["summary"], 800)
            flagged = looks_like_injection(title + " " + summary)
            cats, tks, impact, note = classify(title, summary, f.get("category", ""), held, watch, pats)
            cats, tks = _with_feed_ticker(cats, tks, f.get("ticker"), held, watch)
            if f.get("official"):
                cats = sorted(set(cats) | {"oficial"})
            src = clean_external_text(it.get("source"), 80) or f["name"]
            cur = db.run("""INSERT OR IGNORE INTO news(url,title,source,published,summary,categories,tickers,impact,impact_note,feed,flagged)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                         (url, title, src, _parse_date(it["published"]), summary, json.dumps(cats), json.dumps(tks),
                          impact, note, f["name"], int(flagged)))
            if cur:
                new += 1
                report["flagged"] += int(flagged)
        report["new"] += new
        report["feeds"].append({"name": f["name"], "ok": True, "items": len(items), "new": new})
    return report


def reclassify_all() -> int:
    held = {r["ticker"] for r in db.q("SELECT DISTINCT ticker FROM transactions")}
    watch = {r["ticker"] for r in db.q("SELECT ticker FROM watchlist")}
    pats = _entity_patterns()
    n = 0
    for r in db.q("SELECT id,title,summary,categories,feed FROM news"):
        base = [c for c in json.loads(r["categories"]) if c not in ("mis-inversiones", "investigando")]
        cats, tks, impact, note = classify(r["title"], r["summary"] or "", "", held, watch, pats)
        cats, tks = _with_feed_ticker(sorted(set(cats) | set(base)), tks, _feed_ticker(r["feed"]), held, watch)
        db.run("UPDATE news SET categories=?, tickers=? WHERE id=?", (json.dumps(cats), json.dumps(tks), r["id"]))
        n += 1
    return n
