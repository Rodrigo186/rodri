param([switch]$SinNavegador, [switch]$Demo)
. (Join-Path $PSScriptRoot "_comun.ps1")
if ($Demo) { $Global:RIM_PORT = 8766; $Global:RIM_URL = "http://127.0.0.1:8766" }
if (-not (Test-Path $RIM_PY)) { Write-Err "No esta instalado. Ejecuta primero instalar.bat"; Start-Sleep 5; exit 1 }
if (Test-RimRunning) {
    Write-Ok "Ya estaba en marcha en $RIM_URL"
} else {
    New-Item -ItemType Directory -Force -Path $RIM_DATA, (Join-Path $RIM_ROOT "logs") | Out-Null
    $args2 = @((Join-Path $RIM_ROOT "run.py"))
    if ($Demo) { $args2 += @("--demo", "--port", "8766") }
    $exe = if (Test-Path $RIM_PYW) { $RIM_PYW } else { $RIM_PY }
    $p = Start-Process -FilePath $exe -ArgumentList $args2 -WorkingDirectory $RIM_ROOT -WindowStyle Hidden -PassThru `
        -RedirectStandardError (Join-Path $RIM_ROOT "logs\servidor-error.log")
    $pidFile = if ($Demo) { Join-Path $RIM_DATA "rim-demo.pid" } else { $RIM_PID }
    Set-Content -Path $pidFile -Value $p.Id
    $ok = $false
    for ($i = 0; $i -lt 40; $i++) { Start-Sleep -Milliseconds 500; if (Test-RimRunning) { $ok = $true; break } }
    if (-not $ok) { Write-Err "No arranco. Revisa logs\servidor-error.log o ejecuta diagnostico.bat"; Start-Sleep 8; exit 1 }
    Write-Ok "Servidor iniciado (PID $($p.Id)) en $RIM_URL (solo accesible desde este equipo)"
}
if (-not $SinNavegador) { Start-Process $RIM_URL }
