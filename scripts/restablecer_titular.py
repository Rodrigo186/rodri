"""Restablece el usuario titular si has olvidado la contraseña (con la aplicación DETENIDA).

Borra solo el usuario y sus sesiones; tus datos de cartera se conservan. Al abrir la plataforma
podrás crear de nuevo el titular. Queda registrado en la auditoría.
Uso: python scripts/restablecer_titular.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from rim import audit, db  # noqa: E402

if __name__ == "__main__":
    if input("Escribe RESTABLECER para borrar el usuario titular (los datos se conservan): ").strip() != "RESTABLECER":
        print("Cancelado."); sys.exit(1)
    db.migrate()
    with db.tx() as c:
        c.execute("DELETE FROM sessions"); c.execute("DELETE FROM users"); c.execute("DELETE FROM login_attempts")
    audit.record("local", "titular_restablecido", {"via": "script local"})
    print("Hecho. Inicia la plataforma y crea de nuevo el titular.")
