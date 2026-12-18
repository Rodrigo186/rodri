"""Adaptadores de bróker. Cada adaptador declara sus capacidades REALES; nada se simula.

Arquitectura preparada para conectar brókeres en el futuro: un adaptador nuevo hereda de `base.Broker`,
declara sus capacidades y se registra en `_REGISTRY`. Hoy solo existe el adaptador manual (sin conexión).

OPERACIONES CON DINERO REAL DESACTIVADAS: `REAL_TRADING_ENABLED` es una constante de código (no un ajuste
de la interfaz). Mientras sea False, ningún adaptador puede enviar órdenes aunque declare esa capacidad.
Activarla exigirá un cambio de código revisado y la autorización expresa del titular.
"""
from __future__ import annotations

from .base import Broker
from .manual import ManualBroker

REAL_TRADING_ENABLED = False
_REGISTRY = {"manual": ManualBroker}


def get_broker(name: str | None = None) -> Broker:
    from .. import db
    name = name or db.get_setting("broker", "manual")
    b = _REGISTRY.get(name, ManualBroker)()
    if not REAL_TRADING_ENABLED and b.capabilities.get("place_orders"):
        b.capabilities = {**b.capabilities, "place_orders": False}
    return b


def status() -> dict:
    b = get_broker()
    return {"real_trading_enabled": REAL_TRADING_ENABLED, "connected": False, "broker": b.describe(),
            "message": "No hay ninguna aplicación financiera, banco ni bróker conectado. Las operaciones con dinero real "
                       "están desactivadas: las órdenes son propuestas para estudio; si decides operar, lo haces tú en tu bróker."}
