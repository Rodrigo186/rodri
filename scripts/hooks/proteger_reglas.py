"""Hook PreToolUse de Claude Code: hace cumplir las reglas innegociables de RIM antes de editar ficheros.

Bloquea (código de salida 2, el motivo se le muestra a Claude):
  - activar el dinero real (REAL_TRADING_ENABLED = True) o desactivar el bloqueo de órdenes del bróker;
  - escribir en .env, secrets/, data/, backups/ o logs/ (datos privados y credenciales).
Solo lee la petición de la herramienta por la entrada estándar; no modifica nada ni accede a la red.
"""
import json
import os
import re
import sys

PROHIBIDO_RUTA = re.compile(r"(^|[\\/])(\.env(\.[^\\/]*)?|secrets[\\/].*|data[\\/].*|backups[\\/].*|logs[\\/].*)$")
DINERO_REAL = re.compile(r"REAL_TRADING_ENABLED\s*(:\s*\w+\s*)?=\s*(True|1|true)\b")


def main() -> int:
    try:
        req = json.load(sys.stdin)
    except Exception:
        return 0
    ti = req.get("tool_input") or {}
    path = str(ti.get("file_path") or ti.get("notebook_path") or "")
    root = os.environ.get("CLAUDE_PROJECT_DIR") or req.get("cwd") or os.getcwd()
    try:
        rel = os.path.relpath(path, root) if path else ""
    except ValueError:  # otra unidad en Windows: fuera del proyecto
        rel = ""
    rel = rel.replace("\\", "/")
    if rel.startswith(".."):
        rel = ""  # fuera del proyecto: no aplica la regla de rutas
    if PROHIBIDO_RUTA.search(rel):
        print(f"Bloqueado por las reglas de RIM: no se editan datos privados ni credenciales ({rel}).", file=sys.stderr)
        return 2
    texto = " ".join(str(ti.get(k) or "") for k in ("content", "new_string", "new_source"))
    for e in ti.get("edits") or []:
        texto += " " + str(e.get("new_string") or "")
    if DINERO_REAL.search(texto):
        print("Bloqueado por las reglas de RIM: las operaciones con dinero real están DESACTIVADAS. "
              "Solo el titular puede cambiarlo, de forma expresa y fuera de Claude Code.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
