"""Formato numérico español para mensajes generados por el servidor."""


def eur(x: float | None, d: int = 2) -> str:
    if x is None:
        return "n/d"
    s = f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s + " €"


def pct(x: float | None, d: int = 1) -> str:
    if x is None:
        return "n/d"
    return f"{x * 100:.{d}f}".replace(".", ",") + " %"


def num(x: float | None, d: int = 2) -> str:
    if x is None:
        return "n/d"
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
