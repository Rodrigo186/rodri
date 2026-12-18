"""Copias de seguridad de la base de datos (API de copia en caliente de SQLite)."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from . import audit, config, db

KEEP = 30


def create(label: str = "auto") -> str:
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    name = f"rim-{'demo-' if config.DEMO else ''}{datetime.now():%Y%m%d-%H%M%S}-{label}.db"
    dest = config.BACKUP_DIR / name
    with db._lock:
        target = sqlite3.connect(dest)
        db.conn().backup(target)
        target.close()
    files = sorted(config.BACKUP_DIR.glob("rim-demo-*.db" if config.DEMO else "rim-2*.db"))
    for old in files[:-KEEP]:
        old.unlink(missing_ok=True)
    audit.record("sistema", "copia_seguridad", {"file": name})
    return str(dest)


def list_backups() -> list[dict]:
    if not config.BACKUP_DIR.exists():
        return []
    return [{"file": p.name, "size": p.stat().st_size, "modified": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")}
            for p in sorted(config.BACKUP_DIR.glob("rim-*.db"), reverse=True)]
