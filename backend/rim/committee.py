"""Comité de inversión: reunión diaria del equipo dirigida por Claude Code.

Reúne los datos que preparan los agentes de la plataforma (mercado, cartera, riesgos, noticias, macro y cribado
técnico/fundamental por horizonte) y pide a Claude Code un acta con propuestas para el titular. Nada se ejecuta:
las propuestas son hipótesis de trabajo; las órdenes solo existen si el titular las prepara y aprueba.
Si Claude Code no está disponible, se genera un acta con cálculos locales y se indica claramente.
"""
from __future__ import annotations

import logging
from datetime import date

from . import agents, assistant, audit, db, llm, technical
from .data import overview

log = logging.getLogger("rim.committee")

PROMPT = """Eres el Director de Inversiones y presides el COMITÉ DE INVERSIÓN diario de Rodrigo Investment Management.
Con los DATOS siguientes (preparados por los agentes de la plataforma), redacta el acta del comité en español, en Markdown,
con estas secciones y como máximo unas 700 palabras:

## 1. Mercado hoy
## 2. Nuestra cartera (cuánto tenemos, cuánto hemos ganado, qué va bien y qué va mal)
## 3. Oportunidades a investigar (corto 1-3 meses · medio 3-12 meses · largo > 1 año)
## 4. Riesgos y alertas
## 5. Propuestas para el titular
## 6. Incertidumbre y qué invalidaría estas ideas

Reglas: usa SOLO los datos dados (cita fecha/fuente); si falta algo dilo. Las puntuaciones técnicas son filtros de
cribado con capacidad predictiva limitada, no señales seguras. Para cada propuesta indica importe orientativo en euros
respecto al efectivo disponible, riesgo de pérdida (P10 histórico) y el motivo. Nada de apalancamiento, derivados ni
cortos. No puedes ejecutar nada: el titular decide y, si quiere, prepara la orden en Operaciones y la ejecuta en su banco.
Si no hay efectivo ni posiciones, propón cómo empezar (diversificación, reserva de liquidez) según el perfil."""


def _market_lines() -> list[str]:
    try:
        ov = overview.overview()
    except Exception as e:
        return [f"MERCADO: no disponible ({e})"]
    out = [f"MERCADO (Yahoo Finance, {ov.get('ts') or 'sin fecha'}{'' if ov.get('live') else ', copia guardada'}):"]
    for g in ov.get("groups", []):
        if g["key"] not in ("indices", "sectores", "macro", "espana"):
            continue
        items = [f"{i['name']} {i['day_pct'] * 100:+.2f} % hoy / {i['month_pct'] * 100:+.1f} % 1m"
                 for i in g["items"] if i.get("day_pct") is not None and i.get("month_pct") is not None]
        if items:
            out.append(f"- {g['title']}: " + "; ".join(items))
    return out


def screening() -> dict[str, list[dict]]:
    """Cribado por horizonte del universo (cartera + investigación), con datos locales."""
    rows = []
    for t in agents.tracked_tickers():
        try:
            tech = technical.analyze(t)
            if not tech.get("available"):
                continue
            qs = agents.quality_score(t)
            hs = technical.horizon_scores(tech, qs, None)
            ind = tech["indicators"]
            rows.append({"ticker": t, "hs": hs, "ret_3m": ind.get("ret_3m"), "ret_12m": ind.get("ret_12m"), "rsi": ind.get("rsi14"),
                         "vol": ind.get("vol_1y"), "rr": {k: tech["horizons"][k] for k in tech["horizons"]}})
        except Exception as e:  # un valor con problemas no detiene el comité
            log.warning("Cribado %s: %s", t, e)
    res = {}
    for h in ("corto", "medio", "largo"):
        cand = [r for r in rows if (r["hs"].get(h) or {}).get("score") is not None]
        cand.sort(key=lambda r: -r["hs"][h]["score"])
        res[h] = cand[:5]
    return res


def _screen_lines(sc: dict) -> list[str]:
    hz = {"corto": "corto", "medio": "medio", "largo": "largo"}
    out = ["CRIBADO POR HORIZONTE (puntuación 0-10; distribución histórica de rentabilidades P10/mediana/P90 y prob. de pérdida):"]
    for h, rows in sc.items():
        if not rows:
            out.append(f"- {h}: sin datos suficientes")
            continue
        parts = []
        for r in rows:
            rr = r["rr"].get(hz[h]) or {}
            f = lambda v: "n/d" if v is None else f"{v * 100:+.1f} %"
            parts.append(f"{r['ticker']} {r['hs'][h]['score']}/10 (3m {f(r['ret_3m'])}, 12m {f(r['ret_12m'])}, RSI {'n/d' if r['rsi'] is None else round(r['rsi'])}, "
                         f"P10 {f(rr.get('p10'))}, mediana {f(rr.get('p50'))}, P90 {f(rr.get('p90'))}, prob. pérdida "
                         f"{'n/d' if rr.get('prob_loss') is None else str(round(rr['prob_loss'] * 100)) + ' %'})")
        out.append(f"- {h}: " + "; ".join(parts))
    return out


def build_context() -> str:
    sc = screening()
    return "\n".join(_market_lines() + [assistant.build_context("comité de inversión: cartera completa")] + _screen_lines(sc))


def _local_minutes(ctx: str, reason: str) -> str:
    return ("> **Acta generada sin IA** (" + reason + "). Contiene solo los datos calculados por los agentes de la plataforma; "
            "no incluye interpretación ni propuestas. Instala o inicia sesión en Claude Code para el análisis completo.\n\n```\n"
            + ctx[:6000] + "\n```")


def run() -> dict:
    if db.get_setting("kill_switch", False):
        return {"status": "bloqueado por parada de emergencia"}
    ctx = build_context()
    try:
        text, provider = llm.ask(PROMPT + "\n\nDATOS:\n" + ctx)
        ai = True
    except Exception as e:
        log.warning("Comité sin IA: %s", e)
        text, provider, ai = _local_minutes(ctx, str(e)[:200]), "cálculo local", False
    agents._save("director", "comite", text, None,
                 ["Yahoo Finance", "BCE", "FRED", "SEC EDGAR", "RSS", provider], "media" if ai else "alta",
                 date.today().isoformat())
    audit.record("director", "comite", {"ia": ai, "provider": provider})
    return {"status": "ok", "ai": ai, "provider": provider, "chars": len(text)}


def latest() -> dict | None:
    return db.q1("SELECT id, created_at, content, sources, uncertainty FROM research WHERE agent='director' AND kind='comite' ORDER BY id DESC LIMIT 1")
