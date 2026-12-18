# Instalador de Rodrigo Investment Management (no modifica otros proyectos ni configuraciones del sistema)
. (Join-Path $PSScriptRoot "_comun.ps1")
Write-Host ""
Write-Host "  RODRIGO INVESTMENT MANAGEMENT - Instalacion" -ForegroundColor Cyan
Write-Host "  Carpeta: $RIM_ROOT"
Write-Host ""

$py = Find-Python
if (-not $py) {
    Write-Warn2 "No se encontro Python 3.11 o superior."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $a = Read-Host "  Instalar Python 3.12 (gratuito, oficial) con winget? (s/N)"
        if ($a -match "^[sS]") {
            winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
            $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
            $py = Find-Python
        }
    }
    if (-not $py) { Write-Err "Instala Python 3.12 desde https://www.python.org/downloads/ y vuelve a ejecutar este instalador."; exit 1 }
}
Write-Ok "Python: $py"

if (-not (Test-Path $RIM_PY)) {
    Write-Info "Creando entorno virtual propio (.venv) del proyecto..."
    & $py -m venv $RIM_VENV
}
Write-Info "Instalando dependencias (versiones fijadas, codigo abierto)..."
& $RIM_PY -m pip install --disable-pip-version-check -q --upgrade pip
& $RIM_PY -m pip install --disable-pip-version-check -q -r (Join-Path $RIM_ROOT "requirements.txt")
if ($LASTEXITCODE -ne 0) { Write-Err "Fallo la instalacion de dependencias."; exit 1 }
Write-Ok "Dependencias instaladas"

New-Item -ItemType Directory -Force -Path $RIM_DATA, (Join-Path $RIM_ROOT "backups"), (Join-Path $RIM_ROOT "logs") | Out-Null
& $RIM_PY -c "import sys; sys.path.insert(0, r'$RIM_ROOT\backend'); from rim import db; db.migrate(); print('ok')" | Out-Null
Write-Ok "Base de datos local preparada en data\"

# Accesos directos en el escritorio (solo crea archivos .lnk/.url nuevos)
$desk = [Environment]::GetFolderPath("Desktop")
$sh = New-Object -ComObject WScript.Shell
$lnk = $sh.CreateShortcut((Join-Path $desk "Rodrigo Investment Management.lnk"))
$lnk.TargetPath = Join-Path $RIM_ROOT "scripts\windows\iniciar.bat"
$lnk.WorkingDirectory = $RIM_ROOT
$lnk.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,43"
$lnk.Description = "Iniciar y abrir el panel privado"
$lnk.WindowStyle = 7
$lnk.Save()
$lnk2 = $sh.CreateShortcut((Join-Path $desk "RIM - Detener.lnk"))
$lnk2.TargetPath = Join-Path $RIM_ROOT "scripts\windows\detener.bat"
$lnk2.WorkingDirectory = $RIM_ROOT
$lnk2.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,27"
$lnk2.Save()
Write-Ok "Accesos directos creados en el escritorio"

if (Get-Command claude -ErrorAction SilentlyContinue) { Write-Ok "Claude Code detectado: el asistente usara tu sesion existente" }
else { Write-Warn2 "Claude Code no esta en el PATH: el asistente usara Ollama o respuestas locales. Ver docs\GUIA.md" }
try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:11434/api/tags" | Out-Null; Write-Ok "Ollama detectado (tareas auxiliares)" } catch { Write-Info "Ollama no detectado (opcional)" }

$a = Read-Host "  Iniciar automaticamente al encender sesion en Windows? (s/N)"
if ($a -match "^[sS]") {
    $act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$RIM_ROOT\scripts\windows\iniciar.ps1`" -SinNavegador"
    $trg = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    Register-ScheduledTask -TaskName "RodrigoInvestmentManagement" -Action $act -Trigger $trg -Description "Inicia RIM en localhost" -Force | Out-Null
    Write-Ok "Tarea de inicio automatico creada (solo para tu usuario)"
}
Write-Host ""
Write-Ok "Instalacion completada. Abre 'Rodrigo Investment Management' en el escritorio."
Write-Host "  La primera vez crearas el usuario titular y su contrasena." -ForegroundColor Gray
