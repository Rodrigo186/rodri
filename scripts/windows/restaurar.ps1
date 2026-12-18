# Restaura una copia de seguridad (la base actual se guarda antes)
. (Join-Path $PSScriptRoot "_comun.ps1")
$files = Get-ChildItem (Join-Path $RIM_ROOT "backups") -Filter "rim-*.db" | Where-Object { $_.Name -notlike "*demo*" } | Sort-Object LastWriteTime -Descending
if (-not $files) { Write-Err "No hay copias en backups\"; exit 1 }
for ($i = 0; $i -lt [Math]::Min($files.Count, 20); $i++) { Write-Host ("  {0,2}) {1}  {2}" -f ($i + 1), $files[$i].Name, $files[$i].LastWriteTime) }
$n = Read-Host "  Numero de copia a restaurar (Enter para cancelar)"
if (-not $n) { exit 0 }
$sel = $files[[int]$n - 1]
& (Join-Path $PSScriptRoot "detener.ps1")
$db = Join-Path $RIM_DATA "rim.db"
if (Test-Path $db) { Copy-Item $db ($db + ".antes-de-restaurar-" + (Get-Date -Format "yyyyMMdd-HHmmss")) }
Remove-Item "$db-wal", "$db-shm" -ErrorAction SilentlyContinue
Copy-Item $sel.FullName $db -Force
Write-Ok "Restaurada $($sel.Name). Inicia de nuevo la aplicacion."
