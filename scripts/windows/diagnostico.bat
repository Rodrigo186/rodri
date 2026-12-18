@echo off
rem Ejecuta el script solo en este proceso (no cambia la politica de ejecucion del sistema)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0diagnostico.ps1" %*
