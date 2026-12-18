"""Configuración central. Todo se ejecuta en localhost; los datos quedan en ./data (fuera de git)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("RIM_DATA_DIR", ROOT / "data"))
DEMO = os.environ.get("RIM_DEMO", "0") == "1"
DB_PATH = DATA_DIR / ("demo.db" if DEMO else "rim.db")
BACKUP_DIR = Path(os.environ.get("RIM_BACKUP_DIR", ROOT / "backups"))
LOG_DIR = ROOT / "logs"
REPORTS_DIR = DATA_DIR / ("reports-demo" if DEMO else "reports")
FRONTEND_DIR = ROOT / "frontend"

# Solo se escucha en la interfaz local. No hay opción para exponerlo a Internet.
HOST = "127.0.0.1"
PORT = int(os.environ.get("RIM_PORT", "8765"))

SESSION_HOURS = 12
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_MINUTES = 15

USER_AGENT = os.environ.get("RIM_USER_AGENT", "RodrigoInvestmentManagement/1.0 (uso personal)")
# Las peticiones a la red se pueden desactivar por completo (pruebas / modo sin conexión).
OFFLINE = os.environ.get("RIM_OFFLINE", "0") == "1" or DEMO  # el modo demo nunca accede a la red


def ensure_dirs() -> None:
    for d in (DATA_DIR, BACKUP_DIR, LOG_DIR, REPORTS_DIR):
        d.mkdir(parents=True, exist_ok=True)
