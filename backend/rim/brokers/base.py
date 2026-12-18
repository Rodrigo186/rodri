from __future__ import annotations


class Broker:
    name = "base"
    label = "Base"
    capabilities = {
        "read_balance": False, "read_cash": False, "read_positions": False, "read_history": False,
        "place_orders": False, "withdrawals": False, "transfers": False, "change_credentials": False,
    }
    notes = ""

    def describe(self) -> dict:
        return {"name": self.name, "label": self.label, "capabilities": self.capabilities, "notes": self.notes}

    def submit_order(self, order: dict) -> dict:
        raise NotImplementedError("Este adaptador no puede enviar órdenes")
