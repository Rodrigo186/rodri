# Complementos de Claude Code para RIM: Agent-Reach (lectura de webs/YouTube/GitHub) y requisitos de claude-mem.
# Todo es gratuito y queda limitado a este proyecto: NO se ejecuta "agent-reach setup" (instalaria una skill global
# para todas tus IA y proyectos); la skill de Agent-Reach ya esta en .claude/skills/agent-reach de este proyecto.
# claude-mem y claude-code-setup se activan solo en este proyecto desde .claude/settings.json (Claude Code te
# pedira confirmacion la primera vez que abras la carpeta).
. (Join-Path $PSScriptRoot "_comun.ps1")
Write-Host ""
Write-Host "  RIM - Complementos de Claude Code" -ForegroundColor Cyan
Write-Host ""

function Refresh-Path { $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine") }

# 1) uv (instalador oficial de Astral, gratuito, sin permisos de administrador)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    $a = Read-Host "  Agent-Reach necesita 'uv' (instalador de programas de Python, gratuito). Instalarlo con winget? (s/N)"
    if ($a -match "^[sS]" -and (Get-Command winget -ErrorAction SilentlyContinue)) {
        winget install -e --id astral-sh.uv --scope user --accept-package-agreements --accept-source-agreements
        Refresh-Path
    }
}
if (Get-Command uv -ErrorAction SilentlyContinue) {
    # Version fijada y revisada (v1.6.2). Para actualizar, revisa antes los cambios del repositorio.
    uv tool install --force "git+https://github.com/Panniantong/Agent-Reach@v1.6.2"
    uv tool update-shell | Out-Null
    Refresh-Path
    if (Get-Command agent-reach -ErrorAction SilentlyContinue) {
        Write-Ok "Agent-Reach instalado (canales publicos: web, YouTube, GitHub). No anadas canales con inicio de sesion."
        agent-reach doctor --text
    } else { Write-Warn2 "Agent-Reach instalado; abre una terminal nueva para que aparezca el comando 'agent-reach'." }
} else { Write-Warn2 "Sin 'uv' no se instala Agent-Reach (opcional)." }

# 2) Node.js para claude-mem (memoria entre sesiones de Claude Code)
$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) {
    $a = Read-Host "  claude-mem necesita Node.js 20 o superior (gratuito). Instalar Node.js LTS con winget? (s/N)"
    if ($a -match "^[sS]" -and (Get-Command winget -ErrorAction SilentlyContinue)) {
        winget install -e --id OpenJS.NodeJS.LTS --accept-package-agreements --accept-source-agreements
        Refresh-Path
    }
}
if (Get-Command node -ErrorAction SilentlyContinue) { Write-Ok ("Node.js " + (node --version)) } else { Write-Warn2 "Sin Node.js, claude-mem no funcionara (opcional)." }

Write-Host ""
Write-Info "Siguiente paso: abre Claude Code en esta carpeta y acepta instalar los plugins del proyecto (claude-mem y claude-code-setup)."
Write-Info "claude-mem guarda la memoria en tu equipo (%USERPROFILE%\.claude-mem), separada por proyecto. La telemetria queda desactivada en este proyecto; para desactivarla en todos: npx claude-mem telemetry disable"
Write-Host ""
