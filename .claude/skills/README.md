# Skills instaladas (revisadas)

Ver `THIRD_PARTY_NOTICES.md` en la raíz para origen y licencias. Todas llevan una nota de adaptación
(español, fuentes gratuitas, sin ejecución de órdenes).

- Investigación: investment-research, investment-checklist, quality-screen, management-deep-dive, competitive-analysis, comps-analysis, dcf-model, 3-statement-model, sector-overview
- Resultados y seguimiento: earnings-analysis, earnings-review, thesis-tracker, thesis-drift, catalyst-calendar
- Cartera y riesgo: portfolio-review, portfolio-analysis (*), scenario-analyzer, us-market-bubble-detector
- Ideas y catalizadores: idea-generation (sin cortos), earnings-preview
- Gestión del riesgo por operación: position-sizer, exit-manager, volatility-target-sizer (tope ≤ 100 %), backtest-expert
- Propia del proyecto: comite-inversion (`/comite-inversion`): acta del comité con todo el equipo
- Lectura de contenido público (YouTube, webs, GitHub): agent-reach (requiere `scripts/windows/instalar_complementos.bat`; sin canales con inicio de sesión)
- Calidad de datos: data-quality-checker, return-calculations, performance-metrics, historical-risk
- Auditoría de estrategias y backtests: trading-strategy-auditor, strategy-portfolio-analyzer
- Núcleo de ETF y política de inversión: etf-compare, etf-portfolio, fund-vehicles, rebalancing (*), diversification, investment-policy
- Dividendos: kanchi-dividend-review-monitor, dividend-growth-ranker
- Noticias, eventos y mercado: market-news-analyst, corporate-actions, macro-regime-detector (*), market-breadth-analyzer (*), sector-analyst
- Investigación con fuentes primarias y diario de tesis: holdnote (datos del usuario solo en `.holdnote/me/`, ignorada por git;
  nunca la opción de repositorio de GitHub ni la sincronización con bróker, cuyo script se ha retirado)

(*) portfolio-analysis necesita librerías extra (yfinance, PyPortfolioOpt, matplotlib); macro-regime-detector, requests y
yfinance (sin clave FMP); market-breadth-analyzer, requests; rebalancing, performance-metrics, historical-risk,
return-calculations, diversification y fund-vehicles, numpy; las tarjetas de holdnote, librerías gráficas. Instálalas, si la
usas, en un entorno aparte (`python -m venv .venv-analisis`), nunca en el entorno de la plataforma.
