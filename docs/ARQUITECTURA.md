# Arquitectura

```
Navegador (SPA, ECharts)  ──HTTP 127.0.0.1──►  FastAPI (backend/rim/main.py)
                                                  │
     ┌────────────────────────┬───────────────────┼──────────────────────┬───────────────────┐
  finance / state / risk   orders + brokers    data/* (fuentes)      agents + scheduler     llm / assistant
  (FIFO, TWR, TIR, VaR,    (controles,         Yahoo, Stooq, BCE,    (operaciones, noticias, (Claude Code CLI,
   fiscalidad española)     manual + CSV)       SEC, FRED, RSS        riesgos, auditor…)      solo Claude Code)
                                                  │
                                         SQLite (data/rim.db, WAL) + auditoría encadenada + backups/
```
- `backend/rim/`: `config`, `db` (esquema y migraciones), `auth`, `security`, `audit`, `finance`, `state`, `risk`,
  `simulator`, `strategy`, `technical` (análisis técnico, riesgo/rentabilidad, backtest), `orders`, `brokers/` (adaptadores; dinero real desactivado), `data/` (clientes de fuentes con límite de peticiones
  por servidor), `analysis`, `agents/`, `scheduler`, `alerts`, `reports`, `backup`, `diagnostics`, `assistant`, `llm`.
- `frontend/`: HTML + CSS + módulos JS sin compilación; librerías locales en `vendor/`.
- `scripts/`: Windows (`windows/*.ps1|bat`), `rim_cli.py` (interfaz para Claude Code), `diagnose.py`, `audit_deps.py`.
- Claude Code: `CLAUDE.md`, `.claude/agents/`, `.claude/skills/`, `.claude/settings.json` (permisos).
- Para añadir un bróker con API oficial: implementar `brokers/base.py:Broker` y registrarlo en `brokers/__init__.py`.
