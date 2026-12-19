"""Base de datos SQLite local con esquema versionado."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from . import config

_local = threading.local()
_lock = threading.RLock()

SCHEMA = [
    # v1
    """
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, pw_hash TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS sessions(
        token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, csrf TEXT NOT NULL,
        created_at TEXT NOT NULL, expires_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS login_attempts(ip TEXT, ts TEXT);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS instruments(
        ticker TEXT PRIMARY KEY, name TEXT, type TEXT DEFAULT 'stock', sector TEXT, industry TEXT,
        country TEXT, currency TEXT DEFAULT 'USD', exchange TEXT, isin TEXT, yahoo_symbol TEXT,
        cik TEXT, description TEXT, logo TEXT, ter REAL, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS transactions(
        id INTEGER PRIMARY KEY, date TEXT NOT NULL, ticker TEXT NOT NULL, side TEXT NOT NULL CHECK(side IN ('buy','sell')),
        quantity REAL NOT NULL CHECK(quantity > 0), price REAL NOT NULL CHECK(price >= 0), currency TEXT NOT NULL,
        fx_to_eur REAL NOT NULL DEFAULT 1, fees_eur REAL NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'manual',
        external_id TEXT UNIQUE, note TEXT, order_id INTEGER, created_at TEXT NOT NULL DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS cash_movements(
        id INTEGER PRIMARY KEY, date TEXT NOT NULL,
        type TEXT NOT NULL CHECK(type IN ('deposit','withdrawal','dividend','interest','fee','tax','adjustment')),
        amount_eur REAL NOT NULL, ticker TEXT, source TEXT NOT NULL DEFAULT 'manual', external_id TEXT UNIQUE,
        note TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS prices(
        ticker TEXT NOT NULL, date TEXT NOT NULL, close REAL NOT NULL, currency TEXT, source TEXT,
        PRIMARY KEY(ticker, date));
    CREATE TABLE IF NOT EXISTS quotes(
        ticker TEXT PRIMARY KEY, price REAL NOT NULL, prev_close REAL, currency TEXT, ts TEXT NOT NULL,
        source TEXT NOT NULL, check_source TEXT, check_price REAL, check_diff_pct REAL);
    CREATE TABLE IF NOT EXISTS dividends(
        ticker TEXT NOT NULL, date TEXT NOT NULL, amount REAL NOT NULL, currency TEXT, source TEXT,
        PRIMARY KEY(ticker, date));
    CREATE TABLE IF NOT EXISTS fx_rates(date TEXT NOT NULL, currency TEXT NOT NULL, per_eur REAL NOT NULL, source TEXT,
        PRIMARY KEY(date, currency));
    CREATE TABLE IF NOT EXISTS fundamentals(
        ticker TEXT NOT NULL, metric TEXT NOT NULL, period_end TEXT NOT NULL, fy INTEGER, fp TEXT, form TEXT,
        value REAL NOT NULL, unit TEXT, source TEXT, filed TEXT, PRIMARY KEY(ticker, metric, period_end, fp));
    CREATE TABLE IF NOT EXISTS filings(
        ticker TEXT, form TEXT, filed TEXT, period TEXT, url TEXT PRIMARY KEY, description TEXT);
    CREATE TABLE IF NOT EXISTS macro(
        series TEXT NOT NULL, date TEXT NOT NULL, value REAL NOT NULL, source TEXT, PRIMARY KEY(series, date));
    CREATE TABLE IF NOT EXISTS news(
        id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, title TEXT NOT NULL, source TEXT, published TEXT,
        summary TEXT, categories TEXT DEFAULT '[]', tickers TEXT DEFAULT '[]', impact TEXT, impact_note TEXT,
        feed TEXT, fetched_at TEXT NOT NULL DEFAULT (datetime('now')), flagged INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS watchlist(
        ticker TEXT PRIMARY KEY, note TEXT, added_at TEXT NOT NULL DEFAULT (datetime('now')));
    CREATE TABLE IF NOT EXISTS research(
        id INTEGER PRIMARY KEY, ticker TEXT, kind TEXT NOT NULL, agent TEXT NOT NULL, created_at TEXT NOT NULL,
        content TEXT NOT NULL, sources TEXT DEFAULT '[]', uncertainty TEXT, data_as_of TEXT);
    CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, ticker TEXT NOT NULL, side TEXT NOT NULL,
        quantity REAL NOT NULL, limit_price REAL NOT NULL, currency TEXT NOT NULL, fx_to_eur REAL NOT NULL,
        est_total_eur REAL NOT NULL, est_fees_eur REAL NOT NULL, rationale TEXT, risks TEXT,
        cash_after_eur REAL, allocation_after TEXT, status TEXT NOT NULL, origin TEXT NOT NULL DEFAULT 'usuario',
        idem_key TEXT UNIQUE NOT NULL, checks TEXT, approved_at TEXT, decided_at TEXT, executed_at TEXT,
        broker TEXT, broker_ref TEXT, fill_price REAL, fill_quantity REAL, note TEXT);
    CREATE TABLE IF NOT EXISTS alerts(
        id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, level TEXT NOT NULL, kind TEXT NOT NULL,
        message TEXT NOT NULL, ticker TEXT, dedup TEXT UNIQUE, read INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS snapshots(
        date TEXT PRIMARY KEY, market_value_eur REAL, cost_eur REAL, cash_eur REAL, contributed_eur REAL,
        total_eur REAL, partial INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS audit_log(
        id INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT,
        prev_hash TEXT, hash TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS jobs(
        name TEXT PRIMARY KEY, interval_min INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
        last_run TEXT, last_status TEXT, last_message TEXT);
    CREATE TABLE IF NOT EXISTS chat(
        id INTEGER PRIMARY KEY, ts TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, provider TEXT);
    CREATE TABLE IF NOT EXISTS reports(
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL, created_at TEXT NOT NULL, title TEXT, content TEXT NOT NULL);
    """,
    # v2: desdoblamientos de acciones (splits), para ajustar el número de acciones de los informes anteriores
    """
    CREATE TABLE IF NOT EXISTS splits(
        ticker TEXT NOT NULL, date TEXT NOT NULL, ratio REAL NOT NULL, source TEXT, PRIMARY KEY(ticker, date));
    """,
]


def _connect() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None or getattr(_local, "path", None) != str(config.DB_PATH):
        c = _connect()
        _local.conn = c
        _local.path = str(config.DB_PATH)
    return c


def reset_connection() -> None:
    c = getattr(_local, "conn", None)
    if c is not None:
        c.close()
    _local.conn = None


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    """Transacción explícita (serializada entre hilos)."""
    with _lock:
        c = conn()
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise


def migrate() -> None:
    c = conn()
    c.execute("CREATE TABLE IF NOT EXISTS schema_version(v INTEGER)")
    row = c.execute("SELECT v FROM schema_version").fetchone()
    current = row["v"] if row else 0
    for i, script in enumerate(SCHEMA[current:], start=current + 1):
        c.executescript(script)
        c.execute("DELETE FROM schema_version")
        c.execute("INSERT INTO schema_version(v) VALUES (?)", (i,))


def q(sql: str, args: tuple | list = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def q1(sql: str, args: tuple | list = ()) -> dict[str, Any] | None:
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def run(sql: str, args: tuple | list = ()) -> int:
    with _lock:
        cur = conn().execute(sql, args)
        if sql.lstrip().upper().startswith("INSERT"):
            return cur.lastrowid if cur.rowcount > 0 else 0
        return cur.rowcount


def get_setting(key: str, default: Any = None) -> Any:
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(r["value"]) if r else default


def set_setting(key: str, value: Any) -> None:
    run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)))
