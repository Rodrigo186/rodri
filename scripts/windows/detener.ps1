param([switch]$Demo)
. (Join-Path $PSScriptRoot "_comun.ps1")
$pidFile = if ($Demo) { Join-Path $RIM_DATA "rim-demo.pid" } else { $RIM_PID }
$stopped = $false
if (Test-Path $pidFile) {
    $id = [int](Get-Content $pidFile)
    $proc = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($proc -and $proc.ProcessName -like "python*") { Stop-Process -Id $id -Force; $stopped = $true }
    Remove-Item $pidFile -Force
}
if (-not $stopped) {
    # Respaldo: solo procesos python de ESTE proyecto (run.py en esta carpeta)
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -like "*$RIM_ROOT*run.py*" } | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force; $stopped = $true }
}
if ($stopped) { Write-Ok "Rodrigo Investment Management detenido" } else { Write-Info "No estaba en marcha" }
Start-Sleep 2
