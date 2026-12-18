"""Auditoría de dependencias con pip-audit (base de datos pública de vulnerabilidades, gratuita).

Uso: python scripts/audit_deps.py   (instala pip-audit en el entorno virtual si falta)
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    import pip_audit  # noqa: F401
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "pip-audit"])
sys.exit(subprocess.call([sys.executable, "-m", "pip_audit", "-r", str(ROOT / "requirements.txt"), "--progress-spinner", "off"]))
