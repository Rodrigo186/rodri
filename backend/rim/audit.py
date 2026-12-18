"""Registro de actividad encadenado con hashes (detecta manipulación del historial)."""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone

from . import db

log = logging.getLogger("rim.audit")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def record(actor: str, action: str, detail: dict | None = None) -> None:
    with db._lock:
        prev = db.q1("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1")
        prev_hash = prev["hash"] if prev else "GENESIS"
        ts = now_iso()
        d = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True, default=str)
        h = hashlib.sha256(f"{prev_hash}|{ts}|{actor}|{action}|{d}".encode()).hexdigest()
        db.run("INSERT INTO audit_log(ts,actor,action,detail,prev_hash,hash) VALUES(?,?,?,?,?,?)",
               (ts, actor, action, d, prev_hash, h))
    log.info("%s %s %s", actor, action, d[:300])


def verify_chain() -> dict:
    rows = db.q("SELECT * FROM audit_log ORDER BY id")
    prev = "GENESIS"
    for r in rows:
        h = hashlib.sha256(f"{prev}|{r['ts']}|{r['actor']}|{r['action']}|{r['detail']}".encode()).hexdigest()
        if r["prev_hash"] != prev or r["hash"] != h:
            return {"ok": False, "broken_at": r["id"], "entries": len(rows)}
        prev = r["hash"]
    return {"ok": True, "entries": len(rows)}
