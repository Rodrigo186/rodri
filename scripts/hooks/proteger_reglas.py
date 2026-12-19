"""Hook PreToolUse de Claude Code: hace cumplir las reglas innegociables de RIM antes de editar ficheros o ejecutar comandos.

Bloquea (código de salida 2, el motivo se le muestra a Claude):
  - activar el dinero real (poner a verdadero el interruptor de brokers/__init__.py), editando o desde Bash;
  - escribir en .env, secrets/, data/, backups/ o logs/ de la RAÍZ del proyecto (datos privados y credenciales),
    con Edit/Write o con comandos Bash que escriben, mueven o borran (>, tee, sed -i, rm, mv, cp…).
El código de backend/rim/data/ NO está protegido: es código fuente, no datos.
Es una barrera adicional, no perfecta: un comando muy rebuscado podría esquivarla. Las reglas siguen valiendo igual.
Solo lee la petición de la herramienta por la entrada estándar; no modifica nada ni accede a la red.
"""
import json
import os
import re
import sys

# Rutas relativas a la raíz del proyecto (ancladas al principio)
PROHIBIDO_RUTA = re.compile(r"^(\.env(\.[^/]*)?|secrets(/.*)?|data(/.*)?|backups(/.*)?|logs(/.*)?)$")
DINERO_REAL = re.compile(r"REAL_TRADING_ENABLED\s*(:\s*\w+\s*)?=\s*(True|1|true)\b")
# En Bash: una orden que escribe/mueve/borra y una ruta privada de la raíz (relativa, ./ o $CLAUDE_PROJECT_DIR/)
BASH_ESCRIBE = re.compile(r"(>>?|\btee\b|\bsed\b[^|;&]*\s-i|\brm\b|\bmv\b|\bcp\b|\btruncate\b|\bdd\b|Set-Content|Out-File|Remove-Item)")
BASH_RUTA = re.compile(r"""(?:^|[\s'"=>])(?:\./|"?\$\{?CLAUDE_PROJECT_DIR\}?"?/)?(?:\.env\b|secrets/|data/|backups/|logs/)""")


def _rel(path: str, root: str) -> str:
    try:
        rel = os.path.relpath(path, root) if path else ""
    except ValueError:  # otra unidad en Windows: fuera del proyecto
        return ""
    rel = rel.replace("\\", "/")
    return "" if rel.startswith("..") else rel


def _bloquear(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 2


def main() -> int:
    try:
        req = json.load(sys.stdin)
    except Exception:
        return 0
    ti = req.get("tool_input") or {}
    root = os.environ.get("CLAUDE_PROJECT_DIR") or req.get("cwd") or os.getcwd()
    cmd = str(ti.get("command") or "")
    if cmd:
        if DINERO_REAL.search(cmd):
            return _bloquear("Bloqueado por las reglas de RIM: las operaciones con dinero real están DESACTIVADAS.")
        for parte in re.split(r"[;&|\n]+", cmd):
            if BASH_ESCRIBE.search(parte) and BASH_RUTA.search(parte):
                return _bloquear(f"Bloqueado por las reglas de RIM: no se modifican datos privados ni credenciales ({parte.strip()[:120]}).")
        return 0
    rel = _rel(str(ti.get("file_path") or ti.get("notebook_path") or ""), root)
    if rel and PROHIBIDO_RUTA.match(rel):
        return _bloquear(f"Bloqueado por las reglas de RIM: no se editan datos privados ni credenciales ({rel}).")
    texto = " ".join(str(ti.get(k) or "") for k in ("content", "new_string", "new_source"))
    for e in ti.get("edits") or []:
        texto += " " + str(e.get("new_string") or "")
    if DINERO_REAL.search(texto):
        return _bloquear("Bloqueado por las reglas de RIM: las operaciones con dinero real están DESACTIVADAS. "
                         "Solo el titular puede cambiarlo, de forma expresa y fuera de Claude Code.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
