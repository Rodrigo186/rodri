"""Adaptadores de bróker. Cada adaptador declara sus capacidades REALES; nada se simula."""
from __future__ import annotations

from .base import Broker
from .manual import ManualBroker

_REGISTRY = {"manual": ManualBroker}


def get_broker(name: str | None = None) -> Broker:
    from .. import db
    name = name or db.get_setting("broker", "manual")
    return _REGISTRY.get(name, ManualBroker)()
