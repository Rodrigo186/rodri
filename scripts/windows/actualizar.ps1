# Actualiza el codigo y las dependencias conservando tus datos (copia de seguridad previa)
. (Join-Path $PSScriptRoot "_comun.ps1")
& (Join-Path $PSScriptRoot "detener.ps1")
$db = Join-Path $RIM_DATA "rim.db"
if (Test-Path $db) {
    $bk = Join-Path $RIM_ROOT ("backups\rim-antes-de-actualizar-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".db")
    & $RIM_PY -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $db $bk
    Write-Ok "Copia de seguridad: $bk"
}
if (Test-Path (Join-Path $RIM_ROOT ".git")) {
    Push-Location $RIM_ROOT
    git pull --ff-only
    if ($LASTEXITCODE -ne 0) { Write-Err "No se pudo actualizar con git (cambios locales?)."; Pop-Location; exit 1 }
    Pop-Location
    Write-Ok "Codigo actualizado"
} else { Write-Info "No es un repositorio git: copia la nueva version encima de esta carpeta (sin borrar data\ ni backups\)." }
& $RIM_PY -m pip install --disable-pip-version-check -q -r (Join-Path $RIM_ROOT "requirements.txt")
& $RIM_PY -c "import sys; sys.path.insert(0, r'$RIM_ROOT\backend'); from rim import db; db.migrate()"
Write-Ok "Dependencias y base de datos al dia"
& (Join-Path $PSScriptRoot "iniciar.ps1")
