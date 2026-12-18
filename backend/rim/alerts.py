from __future__ import annotations

from . import audit, db


def add(level: str, kind: str, message: str, ticker: str | None = None, dedup: str | None = None) -> bool:
    return bool(db.run("INSERT OR IGNORE INTO alerts(created_at,level,kind,message,ticker,dedup) VALUES(?,?,?,?,?,?)",
                       (audit.now_iso(), level, kind, message[:500], ticker, dedup)))


def active(limit: int = 50) -> list[dict]:
    return db.q("""SELECT * FROM alerts WHERE read=0 ORDER BY CASE level WHEN 'alta' THEN 0 WHEN 'media' THEN 1 ELSE 2 END,
                   id DESC LIMIT ?""", (limit,))
