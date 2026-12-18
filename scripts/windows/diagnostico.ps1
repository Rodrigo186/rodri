. (Join-Path $PSScriptRoot "_comun.ps1")
Write-Host "  RODRIGO INVESTMENT MANAGEMENT - Diagnostico" -ForegroundColor Cyan
if (-not (Test-Path $RIM_PY)) { Write-Err "Entorno no instalado (.venv). Ejecuta instalar.bat"; Read-Host "Pulsa Enter"; exit 1 }
if (Test-RimRunning) { Write-Ok "Servidor en marcha en $RIM_URL" } else { Write-Warn2 "Servidor detenido" }
$listen = Get-NetTCPConnection -LocalPort $RIM_PORT -State Listen -ErrorAction SilentlyContinue
foreach ($l in $listen) { if ($l.LocalAddress -ne "127.0.0.1") { Write-Err "ATENCION: escucha en $($l.LocalAddress) (deberia ser solo 127.0.0.1)" } else { Write-Ok "Solo escucha en 127.0.0.1" } }
& $RIM_PY (Join-Path $RIM_ROOT "scripts\diagnose.py")
Read-Host "`nPulsa Enter para cerrar"
