"""Autenticación local: un único titular, contraseña con scrypt, sesión en cookie HttpOnly y token CSRF."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from . import audit, config, db
from .security import hash_password, new_token, password_problems, token_hash, verify_password

COOKIE = "rim_session"


def needs_setup() -> bool:
    return db.q1("SELECT COUNT(*) n FROM users")["n"] == 0


def create_user(username: str, password: str) -> None:
    if not needs_setup():
        raise HTTPException(409, "El titular ya está configurado.")
    probs = password_problems(password)
    if probs:
        raise HTTPException(400, " ".join(probs))
    if not username or len(username) < 3:
        raise HTTPException(400, "Usuario demasiado corto.")
    db.run("INSERT INTO users(username, pw_hash) VALUES(?,?)", (username.strip(), hash_password(password)))
    audit.record(username, "usuario.creado")


def _locked(ip: str) -> bool:
    cut = (datetime.now(timezone.utc) - timedelta(minutes=config.LOGIN_LOCK_MINUTES)).isoformat()
    n = db.q1("SELECT COUNT(*) n FROM login_attempts WHERE ip=? AND ts>?", (ip, cut))["n"]
    return n >= config.LOGIN_MAX_ATTEMPTS


def login(username: str, password: str, ip: str) -> tuple[str, str]:
    if _locked(ip):
        raise HTTPException(429, f"Demasiados intentos. Espera {config.LOGIN_LOCK_MINUTES} minutos.")
    u = db.q1("SELECT * FROM users WHERE username=?", (username.strip(),))
    if not u or not verify_password(password, u["pw_hash"]):
        db.run("INSERT INTO login_attempts(ip, ts) VALUES(?,?)", (ip, audit.now_iso()))
        audit.record(username[:40], "login.fallido", {"ip": ip})
        raise HTTPException(401, "Usuario o contraseña incorrectos.")
    db.run("DELETE FROM login_attempts WHERE ip=?", (ip,))
    tok, csrf = new_token(), new_token()
    now = datetime.now(timezone.utc)
    db.run("INSERT INTO sessions(token_hash,user_id,csrf,created_at,expires_at) VALUES(?,?,?,?,?)",
           (token_hash(tok), u["id"], csrf, now.isoformat(), (now + timedelta(hours=config.SESSION_HOURS)).isoformat()))
    db.run("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(),))
    audit.record(u["username"], "login")
    return tok, csrf


def session(request: Request) -> dict:
    tok = request.cookies.get(COOKIE)
    if not tok:
        raise HTTPException(401, "Sesión no iniciada.")
    s = db.q1("""SELECT s.*, u.username FROM sessions s JOIN users u ON u.id=s.user_id WHERE token_hash=?""", (token_hash(tok),))
    if not s or s["expires_at"] < datetime.now(timezone.utc).isoformat():
        raise HTTPException(401, "Sesión caducada.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("x-csrf-token") != s["csrf"]:
            raise HTTPException(403, "Token CSRF no válido.")
    return s


def check_password(username: str, password: str) -> bool:
    u = db.q1("SELECT pw_hash FROM users WHERE username=?", (username,))
    return bool(u and verify_password(password or "", u["pw_hash"]))


def logout(request: Request) -> None:
    tok = request.cookies.get(COOKIE)
    if tok:
        db.run("DELETE FROM sessions WHERE token_hash=?", (token_hash(tok),))


def change_password(username: str, old: str, new: str) -> None:
    if not check_password(username, old):
        raise HTTPException(401, "Contraseña actual incorrecta.")
    probs = password_problems(new)
    if probs:
        raise HTTPException(400, " ".join(probs))
    db.run("UPDATE users SET pw_hash=? WHERE username=?", (hash_password(new), username))
    db.run("DELETE FROM sessions")
    audit.record(username, "contraseña.cambiada")
