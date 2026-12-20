# Desinstalacion segura: no borra tus datos salvo confirmacion expresa. No toca Python, Claude Code ni otros proyectos.
. (Join-Path $PSScriptRoot "_comun.ps1")
& (Join-Path $PSScriptRoot "detener.ps1")
$docs = Join-Path ([Environment]::GetFolderPath("MyDocuments")) "RIM-copias"
New-Item -ItemType Directory -Force -Path $docs | Out-Null
$db = Join-Path $RIM_DATA "rim.db"
if (Test-Path $db) {
    $dest = Join-Path $docs ("rim-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".db")
    & $RIM_PY -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $db $dest
    Write-Ok "Copia final de tus datos en $dest"
}
Unregister-ScheduledTask -TaskName "RodrigoInvestmentManagement" -Confirm:$false -ErrorAction SilentlyContinue
foreach ($desk in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    Remove-Item (Join-Path $desk "Rodrigo Investment Management.lnk"), (Join-Path $desk "RIM - Detener.lnk") -ErrorAction SilentlyContinue
}
Write-Ok "Accesos directos y tarea de inicio eliminados"
if (Test-Path $RIM_VENV) { Remove-Item $RIM_VENV -Recurse -Force; Write-Ok "Entorno virtual eliminado" }
$a = Read-Host "  Borrar TAMBIEN tus datos (data\, backups\, logs\)? Escribe BORRAR para confirmar"
if ($a -ceq "BORRAR") {
    Remove-Item (Join-Path $RIM_ROOT "data"), (Join-Path $RIM_ROOT "backups"), (Join-Path $RIM_ROOT "logs") -Recurse -Force -ErrorAction SilentlyContinue
    Write-Ok "Datos borrados (la copia en $docs se conserva)"
} else { Write-Info "Datos conservados" }
Write-Host "  Puedes borrar la carpeta $RIM_ROOT manualmente si ya no la necesitas." -ForegroundColor Gray
Read-Host "Pulsa Enter para cerrar"
