# Guía de uso — Rodrigo Investment Management

## 1. Qué es y qué no es
- Es una aplicación web **local** (solo en tu ordenador, `127.0.0.1`) para **investigar y evaluar oportunidades de
  inversión a corto (1-3 meses), medio (3-12 meses) y largo plazo** en acciones y ETF: análisis fundamental y técnico,
  noticias, tendencias, comparación de alternativas, relación riesgo/rentabilidad y simulación de carteras.
- **No** es un bróker. **No hay ningún banco, bróker ni aplicación financiera conectado** y las **operaciones con
  dinero real están desactivadas** en el código (`REAL_TRADING_ENABLED = False`). Las órdenes son propuestas de estudio. **No** funciona 24/7: las tareas automáticas solo
  se ejecutan mientras el ordenador está encendido y la aplicación iniciada. Al volver a arrancar, recupera las
  tareas pendientes.
- Los análisis son orientativos, con fecha, fuentes e incertidumbre. No hay garantías de rentabilidad.

## 2. Instalación (Windows 10/11)
Requisitos: Windows 10/11, conexión a Internet para descargar datos públicos. Nada de pago.
1. Copia la carpeta del proyecto donde quieras (sin espacios raros; p. ej. `C:\RIM`).
2. Ejecuta `scripts\windows\instalar.bat`. Hace lo siguiente, sin tocar otros proyectos:
   - busca Python ≥ 3.11 (si no está, ofrece instalar Python 3.12 oficial con `winget`, solo para tu usuario);
   - crea un entorno virtual propio `.venv` e instala las dependencias fijadas en `requirements.txt`;
   - crea `data\`, `backups\` y `logs\` dentro de la carpeta del proyecto;
   - crea dos accesos directos en el menú Inicio (iniciar y detener; busca «Rodrigo»), nada en el escritorio;
   - opcionalmente, una tarea de Windows para arrancar al iniciar sesión (solo tu usuario).
3. Abre el acceso directo **Rodrigo Investment Management**. La primera vez creas el usuario titular
   (contraseña de al menos 12 caracteres con letras y números).

Si Windows bloquea los scripts, los `.bat` ya lanzan PowerShell con `-ExecutionPolicy Bypass` solo para ese script.

## 3. Uso diario
| Acción | Cómo |
|---|---|
| Iniciar | Menú Inicio → «Rodrigo Investment Management» o `scripts\windows\iniciar.bat` |
| Detener | Acceso «RIM - Detener» o `scripts\windows\detener.bat` |
| Demo con datos ficticios | `iniciar-demo.bat` / `detener-demo.bat` (puerto 8766, base de datos aparte) |
| Diagnóstico | `scripts\windows\diagnostico.bat` o página **Ajustes → Diagnóstico** |
| Actualizar | `scripts\windows\actualizar.bat` (copia de seguridad previa + `git pull` + dependencias) |
| Restaurar copia | `scripts\windows\restaurar.bat` (elige una copia de `backups\`) |
| Desinstalar | `scripts\windows\desinstalar.bat` (conserva tus datos salvo que escribas BORRAR) |

Desde el móvil o la tableta: solo si estás en el mismo ordenador o con el acceso remoto privado del apartado 9.

## 4. Pantallas
- **Mercado** (pantalla de inicio, estilo terminal de gráficos): cinta de índices, **gráfico de velas** de cualquier
  símbolo (1 día a máximo; velas de 5 min a 1 mes) con medias 20/50/200, Bollinger, volumen y RSI, y una **lista de
  mercados por pestañas**: índices, bolsa española, grandes de EE. UU. y Europa, ETF, sectores, divisas y materias
  primas, y criptomonedas. Clic en cualquier fila para verla en el gráfico. Además, mapa de calor de sectores, los que
  más suben/bajan de tu universo y un **buscador de cualquier acción, ETF o fondo** (Yahoo Finance) con «Ver gráfico» y
  «Abrir ficha». Si un valor no aparece, escribe el ticker con el sufijo de su bolsa (ITX.MC, SAP.DE…). Datos con unos
  15 minutos de retraso. El análisis técnico tiene capacidad predictiva limitada.
- **Mi portafolio**: franja con **presupuesto inicial → total aportado → lo que tenemos hoy → ganancia total** (€ y %),
  mejor y menos rentable inversión y el botón «Añadir presupuesto» (solo *anota* una aportación; **no mueve dinero** ni
  conecta ningún banco o bróker). Gráfico **«Evolución de mis inversiones»** en euros o en «% ganado» sobre lo aportado,
  y **«Mis inversiones, una a una»**: cuánto metiste en cada una, cuánto vale, cuánto has ganado (latente + ventas +
  dividendos), su rentabilidad y su evolución desde la primera compra, con un gráfico de ganancia por inversión.
  Cómo trabajar con tu banco (p. ej. imagin/CaixaBank): no hay conexión automática (no ofrecen una API pública para
  particulares y además las conexiones están desactivadas por decisión del titular). Tú compras en tu banco y registras
  la compra en **Movimientos** (a mano o con la plantilla CSV); la plataforma calcula todo lo demás.
  Debajo, el panel:
- **Panel**: patrimonio total, capital aportado (dinero que has metido), coste de adquisición (lo que costaron
  las posiciones vivas), valor de mercado, efectivo, plusvalías latentes y realizadas, dividendos, rentabilidad
  total/diaria/mensual/anual (TWR y TIR), historial, distribución, noticias, alertas, órdenes pendientes y
  hora de la última sincronización.
- **Posiciones**: tabla ordenable, buscable y filtrable; gráficos por empresa, sector, país, divisa y tipo de activo.
- **Activo** (clic en un ticker): cotización, gráfico 1D–máx. con zoom y tus compras/ventas marcadas, tu inversión,
  **análisis técnico** (medias 50/200, RSI, MACD, Bollinger, soportes/resistencias, volatilidad, máximos de 52 semanas),
  **riesgo/rentabilidad histórica** a 1 mes, 6 meses y 1 año (peor 10 %, mediana, mejor 10 %, probabilidad de pérdida),
  **métricas ajustadas al riesgo** de los últimos 3 años en euros y con dividendos (Sharpe, Sortino, caída máxima, Calmar,
  beta frente al índice de referencia y correlación con tu cartera),
  fundamentales SEC, dividendos, resultados, noticias, análisis de Claude por horizonte, escenarios y competidores.
  La tarjeta **«Cuánto comprar, stop y objetivo»** es siempre una PROPUESTA: arriesga una fracción fija del patrimonio por
  idea según tu tolerancia (0,5 % baja, 1 % media, 1,5 % alta), coloca el stop por volatilidad o estructura, fija el
  objetivo en 2-3 veces lo arriesgado y recorta el importe con los límites de la cartera, indicando cuál manda. Si ya
  tienes la posición, la revisa frente a las reglas de salida (mantener / revisar / valorar venta). No crea órdenes.
- **Noticias**: categorías (mis inversiones, investigando, tecnología, IA, economía mundial, mercados) y panel macro.
  El «impacto posible» es siempre una **estimación**.
- **Oportunidades**: universo de seguimiento con pestañas **Corto / Medio / Largo**, ordenado por puntuación 0-10 del
  horizonte y, a igualdad, por **rentabilidad por unidad de riesgo** (mediana histórica ÷ pérdida media del peor 10 %).
  Vista «Riesgo y rentabilidad» (P10, mediana, P90, probabilidad de pérdida, Sharpe, Sortino, caída máxima, beta,
  correlación con tu cartera) y vista «Fundamentales». Los criterios que no aplican a un activo (p. ej. el PER en un ETF)
  no cuentan en la nota. Selecciona varias filas y pulsa «Comparar». Son filtros para priorizar, no recomendaciones.
- **Estrategia**: tu perfil, **núcleo y satélite** y comparación de carteras conservadora / equilibrada / agresiva.
  El núcleo son ETF o fondos indexados amplios y baratos para el largo plazo; el satélite, las ideas concretas de corto
  y medio plazo. El satélite tiene un tope sobre el patrimonio (10 %, 20 % o 30 % según tu tolerancia, o el que fijes en
  Riesgos) y otro por idea (5 %). Si se superan, aparece una alerta aquí, en Riesgos y en el panel.
- **Simulador**: proyección con capital inicial, aportación mensual, años, rentabilidad, inflación y comisiones, y
  **simulación histórica de una cartera** en euros: dividendos reinvertidos, comisiones y deslizamiento, IRPF del ahorro
  (cada uno se puede desactivar o ajustar), comparación con un ETF índice de referencia, Sharpe, Sortino, caída máxima,
  resultado por año y por mitades, y avisos de sobreajuste (periodo corto, sesgo de selección, concentración…).
  **Simulado ≠ real**: usa precios pasados y supuestos simplificados; no predice resultados futuros.
- **Operaciones**: preparar, revisar, aprobar, rechazar y registrar órdenes propuestas (ver apartado 6). Dinero real desactivado.
- **Riesgos**: concentración, sectores, divisas, correlación, volatilidad, VaR, crisis, fiscalidad (con arrastre de pérdidas de los cuatro años anteriores), límites (incluidos
  los del satélite),
  modo solo lectura y parada de emergencia.
- **Asistente**, **Informes**, **Equipo** (agentes y tareas), **Movimientos** (alta manual e importación CSV), **Ajustes**.

## 5. Brókeres y aplicaciones financieras
**De momento no hay ninguna conexión** (decisión del titular). La arquitectura está preparada: cada bróker futuro
será un adaptador en `backend/rim/brokers/` que declara sus capacidades reales; aun así, mientras
`REAL_TRADING_ENABLED = False`, ningún adaptador puede enviar órdenes. Mientras tanto, si quieres seguir una cartera:
- **Importar CSV** (Movimientos → Importar): descarga la plantilla, o usa el CSV de tu bróker si las columnas se
  parecen. Se aceptan nombres en español o inglés, números `1.234,56` o `1234.56` y fechas `dd/mm/aaaa` o `aaaa-mm-dd`.
  Columnas: `fecha, tipo (compra/venta/dividendo/aportacion/retirada/comision), ticker, nombre, cantidad, precio,
  divisa, cambio_eur, comisiones_eur, importe_eur, id_externo, nota`. Las filas repetidas se ignoran.
- **Alta manual** de compras, ventas, aportaciones y retiradas.
Cuando decidas qué plataformas conectar, se añadirá el adaptador correspondiente (lectura primero; operar requerirá tu autorización expresa).

## 6. Órdenes: cómo se protege tu dinero
1. Se prepara la orden (tú o un agente). Antes de crearla se muestra: activo, tipo, acciones, precio, total,
   comisiones estimadas, justificación, riesgos, efectivo restante y la distribución resultante.
2. Controles automáticos: efectivo suficiente (sin apalancamiento, contando otras compras pendientes), sin ventas
   en corto, sin duplicados, límites por orden y por día, peso máximo por posición y por sector en las compras
   (sobre el patrimonio), tipos de activo permitidos, modo solo lectura (desactivarlo pide tu contraseña) y parada
   de emergencia.
3. Aprobación: tu contraseña + escribir la frase `APROBAR <número>`. Se revalida todo y se bloquea si el precio
   se ha movido más de un 5 %. Las órdenes caducan a las 72 h.
4. Sin bróker conectado, la orden aprobada queda «Aprobada – ejecutar manualmente»: la plataforma no envía nada. Si
   decides operar, lo haces tú en tu bróker y registras el precio real con «Registrar ejecución». La plataforma
   **nunca** dice que se ha ejecutado si no lo has registrado.
Todo queda en el registro de auditoría encadenado (Ajustes → Auditoría).

## 7. Datos y fuentes (gratuitas)
| Dato | Fuente | Notas |
|---|---|---|
| Cotizaciones, históricos, dividendos | Yahoo Finance (API pública no oficial) | Contraste con Stooq si responde; desde dic. 2026 Stooq bloquea clientes automáticos y las cotizaciones quedan «sin contraste» |
| Tipos de cambio | BCE (SDMX) | Oficiales, diarios |
| Fundamentales y documentos | SEC EDGAR | Solo empresas que reportan en EE. UU. (10-K/20-F). Requiere configurar un contacto en Ajustes |
| Macro | FRED y BCE | |
| Noticias | RSS oficiales (Fed, BCE, SEC) y medios | Titulares externos: no verificados |
Las fuentes no oficiales pueden cambiar o limitar el acceso; el diagnóstico lo detecta. Las frecuencias se
ajustan en **Equipo**, con mínimos para no abusar de los servicios gratuitos.

## 8. Claude Code (única IA)
- La única inteligencia artificial es **tu Claude Code ya instalado**, con tu suscripción actual: sin claves de API ni
  costes adicionales (se elimina `ANTHROPIC_API_KEY` del entorno al llamarlo). No se usa Ollama ni otros modelos.
  Si Claude Code no está disponible, la plataforma solo muestra cálculos locales (sin IA).
- En la plataforma: **Asistente IA** (chat con el contexto de tu cartera) y «Generar análisis actualizado» en cada activo
  (análisis por horizonte con fundamentales, técnico y riesgo/rentabilidad). En Ajustes puedes permitir que use las
  skills instaladas (solo lectura).
- Para investigación profunda abre Claude Code en la carpeta del proyecto: `CLAUDE.md` le da el papel de director de
  inversiones, con 10 agentes (`.claude/agents/`) y 19 skills revisadas (`.claude/skills/`). Ejemplos:
  - «Busca las 3 mejores oportunidades a medio plazo del universo y compáralas»
  - «Analiza NVDA a corto plazo con análisis técnico y riesgo de pérdida»
  - «Simula una cartera 50 % VWCE, 25 % MSFT, 25 % ASML a 5 años y compárala con 100 % VWCE»
  - `/investment-research ASML`, `/quality-screen NVDA MSFT`, `/earnings-review AAPL`, `/scenario-analyzer "El BCE baja tipos"`
  Usan `python scripts/rim_cli.py …` (oportunidades, tecnico, comparar, backtest, fundamentales, noticias…).

## 9. Acceso remoto privado (propuesta — NO activado)
Recomendación: **Tailscale** (plan personal gratuito) o **WireGuard** propio.
- Se instala Tailscale en el PC y en el móvil con tu cuenta; se comparte el puerto solo dentro de tu red privada
  (`tailscale serve --bg 8765`), sin abrir puertos del router ni publicar nada en Internet.
- Habría que añadir el nombre de la máquina Tailscale a los hosts permitidos de la aplicación (hoy solo `127.0.0.1` y `localhost`).
- No usar `tailscale funnel` (eso sí lo publica en Internet). No se activará sin tu autorización expresa.

## 10. Copias de seguridad y privacidad
- Copia automática diaria en `backups\` (se guardan 30) y manual desde Ajustes. Exportación JSON desde Ajustes.
- `data\`, `backups\` y `logs\` están excluidos de git: no subas nunca esas carpetas.
- Recomendado: activar BitLocker en el disco y copiar `backups\` a un disco externo de vez en cuando.

## 11. Problemas frecuentes
| Síntoma | Solución |
|---|---|
| «Puerto ocupado» | `detener.bat` y volver a iniciar |
| Sin cotizaciones | Diagnóstico → Red. Puede ser un límite temporal de la fuente; reintenta más tarde |
| Fundamentales vacíos | Configura el contacto SEC en Ajustes; empresas no estadounidenses pueden no tener datos SEC |
| Olvidé la contraseña | No hay recuperación remota. Restaura una copia o, con la app detenida, borra la tabla de usuarios (se pierde solo el usuario, no los datos) con `python scripts/restablecer_titular.py` (ver `docs/SEGURIDAD.md`) |

## Equipo y comité de inversión
En **Equipo y automatización** ves el organigrama: el Director, ocho departamentos (investigación, financiero, noticias,
macro, carteras, riesgos, operaciones y auditoría), cada uno con su agente automático de la plataforma y su
especialista de Claude Code, más los especialistas de escenarios y segunda opinión. Arriba está el **Comité de
inversión diario**: Claude Code reúne lo que preparan los agentes (mercado, cartera, riesgos, noticias, macro y cribado
por horizonte) y redacta un acta con oportunidades y **propuestas**. Se ejecuta una vez al día mientras la aplicación
está abierta (configurable en «Tareas programadas») o con «Reunir al comité ahora». Consume de tu cuota de Claude Code.
Nunca ejecuta operaciones ni mueve dinero: si te convence una propuesta, la preparas en Operaciones y la ejecutas tú
en tu banco o bróker. Sin Claude Code, el acta se genera solo con cálculos locales y lo indica.

## Complementos de Claude Code (opcionales, solo para este proyecto)
- **claude-code-setup** (Anthropic): analiza el proyecto y recomienda skills, hooks y agentes.
- **claude-mem**: Claude Code recuerda lo trabajado en sesiones anteriores de RIM. La memoria se guarda en tu equipo
  (`%USERPROFILE%\.claude-mem`), separada por proyecto, así que no se mezcla con tu otro proyecto. Telemetría
  desactivada y ocultación de secretos activada en este proyecto. Resume con Claude, así que gasta algo de tu cuota.
  Recuerda que tus datos financieros que vea Claude quedarán en esa memoria local.
- **Agent-Reach**: permite leer contenido público que Claude no alcanza (subtítulos de YouTube, webs, GitHub).
  Se usa sin canales que requieran iniciar sesión.

Instalación: ejecuta `scripts\windows\instalar_complementos.bat` (instala uv, Agent-Reach v1.6.2 y, si falta, Node.js,
siempre preguntando) y luego abre Claude Code en la carpeta del proyecto: te pedirá confirmar los plugins del proyecto.
