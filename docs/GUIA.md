# Guía de uso — Rodrigo Investment Management

## 1. Qué es y qué no es
- Es una aplicación web **local** (solo en tu ordenador, `127.0.0.1`) para seguir tu cartera, investigar empresas
  y ETF, leer noticias, simular estrategias, medir riesgos y **preparar** operaciones para que tú las apruebes.
- **No** es un bróker ni ejecuta operaciones por sí sola. **No** funciona 24/7: las tareas automáticas solo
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
   - crea dos accesos directos en el escritorio (iniciar y detener);
   - opcionalmente, una tarea de Windows para arrancar al iniciar sesión (solo tu usuario).
3. Abre el acceso directo **Rodrigo Investment Management**. La primera vez creas el usuario titular
   (contraseña de al menos 12 caracteres con letras y números).

Si Windows bloquea los scripts, los `.bat` ya lanzan PowerShell con `-ExecutionPolicy Bypass` solo para ese script.

## 3. Uso diario
| Acción | Cómo |
|---|---|
| Iniciar | Acceso directo del escritorio o `scripts\windows\iniciar.bat` |
| Detener | Acceso «RIM - Detener» o `scripts\windows\detener.bat` |
| Demo con datos ficticios | `iniciar-demo.bat` / `detener-demo.bat` (puerto 8766, base de datos aparte) |
| Diagnóstico | `scripts\windows\diagnostico.bat` o página **Ajustes → Diagnóstico** |
| Actualizar | `scripts\windows\actualizar.bat` (copia de seguridad previa + `git pull` + dependencias) |
| Restaurar copia | `scripts\windows\restaurar.bat` (elige una copia de `backups\`) |
| Desinstalar | `scripts\windows\desinstalar.bat` (conserva tus datos salvo que escribas BORRAR) |

Desde el móvil o la tableta: solo si estás en el mismo ordenador o con el acceso remoto privado del apartado 9.

## 4. Pantallas
- **Panel**: patrimonio total, capital aportado (dinero que has metido), coste de adquisición (lo que costaron
  las posiciones vivas), valor de mercado, efectivo, plusvalías latentes y realizadas, dividendos, rentabilidad
  total/diaria/mensual/anual (TWR y TIR), historial, distribución, noticias, alertas, órdenes pendientes y
  hora de la última sincronización.
- **Cartera**: tabla ordenable, buscable y filtrable; gráficos por empresa, sector, país, divisa y tipo de activo.
- **Activo** (clic en un ticker): cotización, gráfico 1D–máx. con zoom y tus compras/ventas marcadas, tu inversión,
  fundamentales SEC, dividendos, resultados, noticias, análisis IA, riesgos, escenarios y competidores.
- **Noticias**: categorías (mis inversiones, investigando, tecnología, IA, economía mundial, mercados) y panel macro.
  El «impacto posible» es siempre una **estimación**.
- **Oportunidades**: universo de seguimiento con calidad, crecimiento, valoración y escenarios.
- **Estrategia**: tu perfil y comparación de carteras conservadora / equilibrada / agresiva con % y €.
- **Simulador**: capital inicial, aportación mensual, años, rentabilidad, inflación y comisiones. **Simulado ≠ real.**
- **Operaciones**: preparar, revisar, aprobar, rechazar y registrar órdenes (ver apartado 6).
- **Riesgos**: concentración, sectores, divisas, correlación, volatilidad, VaR, crisis, fiscalidad, límites,
  modo solo lectura y parada de emergencia.
- **Asistente**, **Informes**, **Equipo** (agentes y tareas), **Movimientos** (alta manual e importación CSV), **Ajustes**.

## 5. Conexión con tu bróker («Portfolio»)
No se ha encontrado ninguna integración oficial de «Portfolio» accesible desde este sistema, por lo que **no hay
lectura automática de saldo ni envío de órdenes**. Lo que sí funciona:
- **Importar CSV** (Movimientos → Importar): descarga la plantilla, o usa el CSV de tu bróker si las columnas se
  parecen. Se aceptan nombres en español o inglés, números `1.234,56` o `1234.56` y fechas `dd/mm/aaaa` o `aaaa-mm-dd`.
  Columnas: `fecha, tipo (compra/venta/dividendo/aportacion/retirada/comision), ticker, nombre, cantidad, precio,
  divisa, cambio_eur, comisiones_eur, importe_eur, id_externo, nota`. Las filas repetidas se ignoran.
- **Alta manual** de compras, ventas, aportaciones y retiradas.
Si tu plataforma ofrece API oficial o exportación, indícalo y se podrá añadir un adaptador en `backend/rim/brokers/`.

## 6. Órdenes: cómo se protege tu dinero
1. Se prepara la orden (tú o un agente). Antes de crearla se muestra: activo, tipo, acciones, precio, total,
   comisiones estimadas, justificación, riesgos, efectivo restante y la distribución resultante.
2. Controles automáticos: efectivo suficiente (sin apalancamiento, contando otras compras pendientes), sin ventas
   en corto, sin duplicados, límites por orden y por día, tipos de activo permitidos, modo solo lectura y parada
   de emergencia.
3. Aprobación: tu contraseña + escribir la frase `APROBAR <número>`. Se revalida todo y se bloquea si el precio
   se ha movido más de un 5 %. Las órdenes caducan a las 72 h.
4. Con el bróker manual, la orden aprobada queda «Aprobada – ejecutar manualmente». La ejecutas tú en tu bróker y
   registras el precio real con «Registrar ejecución». La plataforma **nunca** dice que se ha ejecutado si no lo has registrado.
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

## 8. Asistente IA y Claude Code
- El chat de la plataforma usa **tu Claude Code ya instalado** (`claude -p`, sin herramientas por defecto) con tu
  suscripción existente; no se compra acceso a API y se elimina `ANTHROPIC_API_KEY` del entorno para no generar cargos.
  Si Claude Code no está disponible, usa **Ollama** (modelos locales gratuitos) y, si tampoco, respuestas locales basadas en tus datos.
- Ollama (opcional): instala desde ollama.com y ejecuta `ollama pull llama3.2:3b` (o `qwen2.5:7b` si tu equipo lo permite).
- Para investigación profunda, abre Claude Code en la carpeta del proyecto: `CLAUDE.md` le asigna el papel de
  director de inversiones, con agentes en `.claude/agents/` y skills revisadas en `.claude/skills/`. Ejemplos:
  `/investment-research ASML`, `/quality-screen NVDA MSFT`, `/portfolio-review`, `/scenario-analyzer "El BCE baja tipos"`.
  Usan `python scripts/rim_cli.py ...` para leer tus datos locales.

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
