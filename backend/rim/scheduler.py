"""Automatización: tareas periódicas mientras la aplicación está en marcha.

Solo funciona mientras el ordenador está encendido y el servicio iniciado (no es 24/7).
Las frecuencias son configurables y respetan los límites de las fuentes gratuitas.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from . import agents, audit, backup, committee, config, db, reports

log = logging.getLogger("rim.scheduler")

JOBS = {
    "cotizaciones": (30, "Actualizar cotizaciones y tipos de cambio", agents.operativo_sync_quotes),
    "noticias": (60, "Monitorizar noticias", agents.noticias_run),
    "riesgos": (120, "Análisis de riesgos y alertas", agents.riesgos_run),
    "auditoria": (360, "Auditoría de datos y cálculos", agents.auditor_run),
    "historicos": (1440, "Históricos de precios y dividendos", agents.operativo_sync_history),
    "macro": (1440, "Indicadores macroeconómicos", agents.macro_run),
    "fundamentales": (10080, "Fundamentales SEC EDGAR y cribado", lambda: (agents.financiero_refresh(), agents.investigacion_screen())),
    "comite": (1440, "Comité de inversión diario (Claude Code)", committee.run),
    "informe_diario": (1440, "Informe diario", lambda: reports.generate("diario")),
    "informe_semanal": (10080, "Informe semanal", lambda: reports.generate("semanal")),
    "informe_mensual": (43200, "Informe mensual", lambda: reports.generate("mensual")),
    "copia_seguridad": (1440, "Copia de seguridad", lambda: backup.create("auto")),
}
MIN_INTERVAL = {"cotizaciones": 5, "noticias": 15, "comite": 240}

_thread: threading.Thread | None = None
_stop = threading.Event()
_running: set[str] = set()


# Tareas que consumen la cuota de Claude Code: nunca se lanzan solas nada más instalar ni en modo demo.
COSTOSAS = {"comite"}


def init_jobs() -> None:
    for name, (iv, _, _) in JOBS.items():
        if name in COSTOSAS:
            # Primera ejecución automática al cabo de un intervalo completo (el titular puede lanzarlo antes a mano)
            db.run("INSERT OR IGNORE INTO jobs(name, interval_min, enabled, last_run, last_status, last_message) "
                   "VALUES(?,?,1,?,?,?)", (name, iv, audit.now_iso(), "pendiente", "Programado; aún no se ha reunido"))
            db.run("UPDATE jobs SET last_run=? WHERE name=? AND last_run IS NULL", (audit.now_iso(), name))
        else:
            db.run("INSERT OR IGNORE INTO jobs(name, interval_min, enabled) VALUES(?,?,1)", (name, iv))


def list_jobs() -> list[dict]:
    rows = {r["name"]: r for r in db.q("SELECT * FROM jobs")}
    return [{**rows.get(n, {}), "name": n, "label": JOBS[n][1], "running": n in _running} for n in JOBS]


def update_job(name: str, interval_min: int | None, enabled: bool | None) -> None:
    if name not in JOBS:
        raise KeyError(name)
    if interval_min is not None:
        interval_min = max(int(interval_min), MIN_INTERVAL.get(name, 15))
        db.run("UPDATE jobs SET interval_min=? WHERE name=?", (interval_min, name))
    if enabled is not None:
        db.run("UPDATE jobs SET enabled=? WHERE name=?", (int(enabled), name))


def run_job(name: str, actor: str = "planificador") -> dict:
    if name in _running:
        return {"status": "ya en ejecución"}
    if db.get_setting("kill_switch", False):
        return {"status": "bloqueado por parada de emergencia"}
    _running.add(name)
    t0 = time.time()
    try:
        res = JOBS[name][2]()
        status, msg = "ok", str(agents._short(res))[:500]
    except Exception as e:
        log.exception("Tarea %s", name)
        status, msg = "error", str(e)[:500]
    finally:
        _running.discard(name)
    db.run("UPDATE jobs SET last_run=?, last_status=?, last_message=? WHERE name=?",
           (audit.now_iso(), status, f"{msg} ({time.time() - t0:.1f}s)", name))
    if actor != "planificador":
        audit.record(actor, "tarea.manual", {"job": name, "status": status})
    return {"status": status, "message": msg}


def _due(job: dict) -> bool:
    if not job["enabled"]:
        return False
    if job["name"] in COSTOSAS and config.DEMO:
        return False
    if not job["last_run"]:
        return True
    last = datetime.fromisoformat(job["last_run"])
    return datetime.now(timezone.utc) - last >= timedelta(minutes=job["interval_min"])


def _loop() -> None:
    time.sleep(10)
    while not _stop.is_set():
        try:
            if not db.get_setting("kill_switch", False) and db.get_setting("automation", True):
                for job in db.q("SELECT * FROM jobs ORDER BY name"):
                    if _stop.is_set():
                        break
                    if job["name"] in JOBS and _due(job):
                        run_job(job["name"])
        except Exception:
            log.exception("Planificador")
        _stop.wait(30)


def start() -> None:
    global _thread
    init_jobs()
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="rim-scheduler", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
