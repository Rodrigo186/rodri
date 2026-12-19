# Componentes de terceros

| Componente | Origen | Licencia | Ubicación |
|---|---|---|---|
| Skills idea-generation, earnings-preview (commit 18162e3) | github.com/anthropics/financial-services-plugins | Apache-2.0 | `.claude/skills/` (LICENSE en cada carpeta) |
| Skills dcf-model, comps-analysis, competitive-analysis, 3-statement-model, earnings-analysis, sector-overview, catalyst-calendar | github.com/anthropics/financial-services | Apache-2.0 | `.claude/skills/` (LICENSE en cada carpeta) |
| Skill portfolio-analysis | github.com/sk2977/PortfolioAnalysis-Public | MIT | `.claude/skills/portfolio-analysis` |
| Skills investment-checklist, investment-research, earnings-review, thesis-tracker, thesis-drift, portfolio-review, management-deep-dive, quality-screen + herramientas | github.com/FernandoAbishai/ai-value-investing-agents | MIT | `.claude/skills/`, `tools/value_investing/` |
| Skills us-market-bubble-detector, scenario-analyzer, data-quality-checker, position-sizer, backtest-expert, exit-manager, volatility-target-sizer (commit 29433b8) + agentes scenario-analyst, strategy-reviewer | github.com/tradermonty/claude-trading-skills | MIT | `.claude/skills/`, `.claude/agents/` |
| fredtai/Fintech-research | github.com/fredtai/Fintech-research | Apache-2.0 | Solo consultado como referencia; no se copia código |
| Skill agent-reach (v1.6.2, commit 3bf3f00); el programa se instala aparte con uv | github.com/Panniantong/Agent-Reach | MIT | `.claude/skills/agent-reach` |
| Plugins claude-mem (thedotmack/claude-mem, Apache-2.0) y claude-code-setup (anthropics/claude-plugins-official) | GitHub | Apache-2.0 | Solo activados en `.claude/settings.json` de este proyecto; no se copia su código |
| Apache ECharts 5.6.0 | echarts.apache.org | Apache-2.0 | `frontend/vendor/echarts` |
| Inter, JetBrains Mono | rsms.me/inter, jetbrains.com/mono | SIL OFL 1.1 | `frontend/vendor/fonts` |
| FastAPI, Starlette, Pydantic, Uvicorn y dependencias | PyPI | MIT / BSD | `requirements.txt` |

Modificaciones en las skills: nota de adaptación al inicio de cada `SKILL.md` (español, solo fuentes gratuitas,
sin ejecución de órdenes), cabecera `name/description` en las skills de value-investing, rutas `~/` → `data/informes/`
y `python3` → `python` (Windows). Excluidas tras la revisión: skills de trading a corto plazo, opciones, cripto,
las que requieren claves de pago, instaladores, hooks y ficheros `.mcp.json`.
