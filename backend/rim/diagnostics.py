"""Diagnóstico del sistema: entorno, base de datos, fuentes de datos, IA y seguridad."""
from __future__ import annotations

import platform
import sys
import time

from . import __version__, audit, config, db, llm
from .data import http


def _probe(url: str) -> dict:
    t0 = time.time()
    try:
        http.get(url, timeout=12, retries=0)
        return {"ok": True, "ms": int((time.time() - t0) * 1000)}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


SOURCES = {
    "Yahoo Finance (cotizaciones)": "https://query1.finance.yahoo.com/v8/finance/chart/AAPL?range=1d&interval=1d",
    "Stooq (contraste de precios)": "https://stooq.com/q/l/?s=aapl.us&f=sd2t2ohlcv&h&e=csv",
    "BCE (tipos de cambio)": "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?lastNObservations=1&format=csvdata",
    "SEC EDGAR (fundamentales)": "https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/dei/EntityCommonStockSharesOutstanding.json",
    "FRED (macro EE. UU.)": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=FEDFUNDS&cosd=2025-01-01",
}


def run(network: bool = False) -> dict:
    checks = []
    def add(group, name, ok, detail=""):
        checks.append({"group": group, "name": name, "ok": ok, "detail": detail})
    add("Entorno", "Python", sys.version_info >= (3, 11), sys.version.split()[0])
    add("Entorno", "Sistema operativo", True, f"{platform.system()} {platform.release()}")
    add("Entorno", "Versión de la aplicación", True, __version__ + (" (MODO DEMOSTRACIÓN)" if config.DEMO else ""))
    add("Entorno", "Escucha solo en localhost", config.HOST == "127.0.0.1", f"{config.HOST}:{config.PORT}")
    try:
        n = db.q1("PRAGMA integrity_check")
        add("Base de datos", "Integridad SQLite", list(n.values())[0] == "ok", str(config.DB_PATH))
    except Exception as e:
        add("Base de datos", "Integridad SQLite", False, str(e))
    ch = audit.verify_chain()
    add("Seguridad", "Registro de auditoría encadenado", ch["ok"], f"{ch['entries']} entradas")
    nu = db.q1("SELECT COUNT(*) n FROM users")["n"]
    add("Seguridad", "Titular configurado", nu == 1, "sí" if nu == 1 else "pendiente: crea la cuenta al abrir la plataforma")
    add("Seguridad", "Parada de emergencia", True, "ACTIVA" if db.get_setting("kill_switch", False) else "desactivada")
    add("Seguridad", "Modo solo lectura", True, "ACTIVO" if db.get_setting("read_only", False) else "desactivado")
    add("Seguridad", "Contacto SEC configurado (User-Agent)", bool(db.get_setting("sec_contact")),
        "La SEC exige identificarse; configúralo en Ajustes" if not db.get_setting("sec_contact") else "")
    st = llm.status()
    add("IA", "Claude Code (CLI) instalado", bool(st["claude_cli"]), st["claude_cli"] or "no encontrado en PATH")
    add("IA", "Ollama (modelos locales)", bool(st["ollama_models"]), ", ".join(st["ollama_models"]) or "no disponible en 127.0.0.1:11434")
    add("Bróker", "Integración Portfolio", False,
        "No hay API oficial conectada: modo manual + importación CSV. Las órdenes aprobadas se ejecutan a mano en tu bróker.")
    jobs = db.q("SELECT name,last_status,last_run FROM jobs")
    for j in jobs:
        if j["last_status"] == "error":
            add("Automatización", f"Tarea {j['name']}", False, f"último error {j['last_run']}")
    if network:
        for name, url in SOURCES.items():
            r = _probe(url)
            detail = f"{r.get('ms', '')} ms" if r["ok"] else r.get("error", "")
            if name.startswith("Stooq") and not r["ok"]:
                detail = "no disponible (Stooq bloquea clientes automáticos); las cotizaciones se muestran «sin contraste»"
            add("Fuentes de datos", name, r["ok"], detail)
    for host, st_ in http.STATS.items():
        if st_["error"]:
            add("Uso de red", host, st_["ok"] > 0, f"ok {st_['ok']} · errores {st_['error']} · {st_['last_error']}")
    return {"checks": checks, "ok": all(c["ok"] for c in checks if c["group"] not in ("Bróker", "IA")), "ts": audit.now_iso()}
