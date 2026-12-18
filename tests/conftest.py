import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["FASTAPI_OTEL_AUTO_CONFIGURE"] = "false"


@pytest.fixture()
def demo_client(monkeypatch):
    """Cliente HTTP sobre una base de datos de demostración nueva y aislada (sin red)."""
    tmp = tempfile.mkdtemp(prefix="rim-test-")
    from rim import config, db
    monkeypatch.setattr(config, "DATA_DIR", Path(tmp))
    monkeypatch.setattr(config, "DB_PATH", Path(tmp) / "demo.db")
    monkeypatch.setattr(config, "BACKUP_DIR", Path(tmp) / "b")
    monkeypatch.setattr(config, "REPORTS_DIR", Path(tmp) / "r")
    monkeypatch.setattr(config, "DEMO", True)
    monkeypatch.setattr(config, "OFFLINE", True)
    monkeypatch.setattr(config, "START_SCHEDULER", False, raising=False)
    db.reset_connection()
    from fastapi.testclient import TestClient
    from rim.main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/setup", json={"username": "titular", "password": "ClaveDePrueba2026"})
        assert r.status_code == 200, r.text
        c.headers["x-csrf-token"] = r.json()["csrf"]
        yield c
    db.reset_connection()


@pytest.fixture()
def empty_db(monkeypatch):
    tmp = tempfile.mkdtemp(prefix="rim-unit-")
    from rim import config, db
    monkeypatch.setattr(config, "DB_PATH", Path(tmp) / "t.db")
    monkeypatch.setattr(config, "DATA_DIR", Path(tmp))
    monkeypatch.setattr(config, "OFFLINE", True)
    db.reset_connection()
    db.migrate()
    yield db
    db.reset_connection()
