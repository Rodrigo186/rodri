"""Arranque del servidor: python run.py [--demo] [--port 8765]"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

# Sin telemetría: FastAPI no exporta nada salvo configuración explícita; se fuerza a desactivado.
os.environ["FASTAPI_OTEL_AUTO_CONFIGURE"] = "false"
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

if "--demo" in sys.argv:
    os.environ["RIM_DEMO"] = "1"
if "--port" in sys.argv:
    os.environ["RIM_PORT"] = sys.argv[sys.argv.index("--port") + 1]

import uvicorn  # noqa: E402

from rim import config  # noqa: E402

if __name__ == "__main__":
    print(f"Rodrigo Investment Management -> http://{config.HOST}:{config.PORT}  (Ctrl+C para detener)")
    uvicorn.run("rim.main:app", host=config.HOST, port=config.PORT, log_level="warning", proxy_headers=False,
                server_header=False)
