# Funciones comunes de los scripts de Rodrigo Investment Management (Windows PowerShell 5.1+)
$ErrorActionPreference = "Stop"
$Global:RIM_ROOT = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Global:RIM_VENV = Join-Path $RIM_ROOT ".venv"
$Global:RIM_PY   = Join-Path $RIM_VENV "Scripts\python.exe"
$Global:RIM_PYW  = Join-Path $RIM_VENV "Scripts\pythonw.exe"
$Global:RIM_DATA = Join-Path $RIM_ROOT "data"
$Global:RIM_PID  = Join-Path $RIM_DATA "rim.pid"
$Global:RIM_PORT = 8765
$Global:RIM_URL  = "http://127.0.0.1:$RIM_PORT"

function Write-Ok($m)   { Write-Host "  [OK] $m" -ForegroundColor Green }
function Write-Info($m) { Write-Host "  ... $m" -ForegroundColor Gray }
function Write-Warn2($m){ Write-Host "  [!] $m" -ForegroundColor Yellow }
function Write-Err($m)  { Write-Host "  [X] $m" -ForegroundColor Red }

function Test-RimRunning {
    try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "$RIM_URL/api/auth/status"; return $r.StatusCode -eq 200 } catch { return $false }
}

function Find-Python {
    $cands = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in @("3.13", "3.12", "3.11")) {
            try { $p = & py "-$v" -c "import sys; print(sys.executable)" 2>$null; if ($LASTEXITCODE -eq 0 -and $p) { $cands += $p.Trim() } } catch {}
        }
    }
    foreach ($n in @("python", "python3")) {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c -and $c.Source -notlike "*WindowsApps*") { $cands += $c.Source }
    }
    foreach ($p in $cands) {
        try { $ok = & $p -c "import sys; print(1 if sys.version_info >= (3, 11) else 0)" 2>$null; if ($ok -eq "1") { return $p } } catch {}
    }
    return $null
}
