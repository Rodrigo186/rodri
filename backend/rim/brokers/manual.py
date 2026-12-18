"""Adaptador manual: la plataforma prepara, valida y registra; tú ejecutas la orden en tu bróker.

Es el modo por defecto porque en el entorno de instalación no se encontró una API oficial de 'Portfolio'
accesible. Las posiciones se sincronizan por importación CSV o registro manual. Ninguna orden se marca
como ejecutada hasta que registras la ejecución real (precio y cantidad de tu confirmación del bróker).
"""
from __future__ import annotations

from .base import Broker


class ManualBroker(Broker):
    name = "manual"
    label = "Manual / importación CSV"
    capabilities = {
        "read_balance": False, "read_cash": False, "read_positions": False, "read_history": False,
        "import_csv": True, "place_orders": False, "withdrawals": False, "transfers": False,
        "change_credentials": False,
    }
    notes = ("Sin conexión de API con el bróker: importa movimientos en CSV o regístralos manualmente. "
             "Las órdenes aprobadas se ejecutan a mano en tu bróker y después se registra la ejecución real.")
