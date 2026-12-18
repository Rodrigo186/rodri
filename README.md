# Rodrigo Investment Management

Plataforma **privada y local** de investigación y gestión de inversiones a largo plazo, dirigida con Claude Code.
Coste: 0 € (código abierto y fuentes de datos gratuitas). Funciona en `http://127.0.0.1:8765` y no se publica en Internet.

> **Importante.** No hay conexión automática con un bróker: no existe una API oficial de «Portfolio» disponible
> para este sistema. La cartera se carga con movimientos manuales o importando el CSV que exporta tu bróker.
> Ninguna orden se envía sola: la plataforma prepara, revisa y registra; la ejecución real la haces tú en tu
> bróker tras aprobarla expresamente. Nada de esto es asesoramiento financiero ni garantiza rentabilidades.

## Inicio rápido (Windows)
1. Descarga o clona el repositorio en una carpeta propia (p. ej. `C:\RIM`).
2. Doble clic en `scripts\windows\instalar.bat` (instala Python 3.12 si falta, crea `.venv` y los accesos directos).
3. Doble clic en el acceso directo **Rodrigo Investment Management** del escritorio y crea tu usuario titular.
4. Para probar sin tus datos: `scripts\windows\iniciar-demo.bat` (datos ficticios, puerto 8766).

Guía completa: [docs/GUIA.md](docs/GUIA.md) · Seguridad: [docs/SEGURIDAD.md](docs/SEGURIDAD.md) ·
Arquitectura: [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) · Licencias: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

## Linux / macOS (desarrollo)
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python run.py --demo --port 8766     # demo
python run.py                        # datos reales en data/
python -m pytest -q                  # tests
```
