#!/usr/bin/env bash
# Lanzador del hook de RIM. Busca un Python que funcione (venv del proyecto, py -3, python3, python).
# Si no encuentra ninguno, BLOQUEA (exit 2): sin comprobación no se edita nada.
H="${CLAUDE_PROJECT_DIR:-.}/scripts/hooks/proteger_reglas.py"
IN="$(cat)"
for p in "${CLAUDE_PROJECT_DIR:-.}/.venv/Scripts/python.exe" "${CLAUDE_PROJECT_DIR:-.}/.venv/bin/python"; do
  if [ -x "$p" ]; then printf '%s' "$IN" | "$p" "$H"; exit $?; fi
done
if command -v py >/dev/null 2>&1; then printf '%s' "$IN" | py -3 "$H"; exit $?; fi
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import sys" >/dev/null 2>&1; then printf '%s' "$IN" | "$p" "$H"; exit $?; fi
done
echo "Bloqueado por las reglas de RIM: no se encontró Python para comprobar la acción (instala RIM con scripts/windows/instalar.bat)." >&2
exit 2
