"""Diagnóstico desde la línea de comandos: python scripts/diagnose.py [--sin-red]"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Si se lanza con el Python del sistema, reutiliza el entorno virtual de la plataforma.
_VENV_PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if _VENV_PY.exists() and Path(sys.prefix).resolve() != (ROOT / ".venv").resolve() and not os.environ.get("RIM_CLI_REEXEC"):
    import subprocess
    os.environ["RIM_CLI_REEXEC"] = "1"
    sys.exit(subprocess.call([str(_VENV_PY), *sys.argv]))
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("FASTAPI_OTEL_AUTO_CONFIGURE", "false")

from rim import db, diagnostics  # noqa: E402

db.migrate()
from rim.main import _apply_user_agent  # noqa: E402

_apply_user_agent()
res = diagnostics.run(network="--sin-red" not in sys.argv)
group = None
for c in res["checks"]:
    if c["group"] != group:
        group = c["group"]
        print(f"\n== {group}")
    print(f"  [{'OK' if c['ok'] else '!!'}] {c['name']}: {c['detail']}")
print("\nResultado:", "CORRECTO" if res["ok"] else "HAY PUNTOS A REVISAR (ver !!)")
