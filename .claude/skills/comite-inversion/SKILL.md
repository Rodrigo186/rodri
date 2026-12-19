---
name: comite-inversion
description: Úsala cuando el titular pregunte qué hacer con su dinero o su cartera, pida una revisión general o el informe del día. Reúne al comité de inversión de RIM: estado del mercado y de la cartera, oportunidades a corto, medio y largo plazo, tamaño de posición, salidas y riesgos, con propuestas para el titular (nunca ejecutadas). Uso: /comite-inversion [foco opcional, p. ej. "invertir 5000 € a medio plazo"]
---

# Comité de inversión (RIM)

Skill propia del proyecto. Responde en español y sigue las reglas de `CLAUDE.md`: nada de dinero real, transferencias,
apalancamiento, derivados ni cortos; no inventes datos; las señales técnicas son hipótesis con capacidad predictiva limitada.

## 1. Datos (en paralelo cuando se pueda)
- `python scripts/rim_cli.py resumen`, `posiciones`, `riesgos`, `perfil`, `macro`, `noticias`
- `python scripts/rim_cli.py oportunidades --horizonte corto` (y `medio`, `largo`)
- Para los 3-5 mejores candidatos y para cada posición: `python scripts/rim_cli.py tecnico T` y, si es una empresa, `fundamentales T`.
- Si los datos tienen más de un día, indícalo (o pide al titular que pulse «Sincronizar»; `sincronizar` requiere su permiso).

## 2. Análisis del equipo
- **investigacion / financiero**: tesis en una frase por candidato, con fecha y fuente de cada dato.
- **position-sizer**: importe orientativo de cada compra con un riesgo por operación del 0,5-1 % del patrimonio y el efectivo disponible.
- **exit-manager**: para cada posición abierta, mantener o vender (stop, objetivo, tiempo, caída) como propuesta.
- **riesgos**: concentración, divisa, correlación; usa el agente `riesgos` si se proponen cambios relevantes.
- **auditor**: pasa el acta por el agente `auditor` antes de presentarla.
- Foco del titular (argumentos): $ARGUMENTS

## 3. Acta (máx. ~800 palabras)
1. Mercado hoy · 2. Nuestra cartera (aportado, valor hoy, ganancia, qué va bien/mal) · 3. Oportunidades por horizonte
(P10/mediana/P90, probabilidad de pérdida, caída máxima, volatilidad) · 4. Riesgos · 5. Propuestas con importe y qué las
invalidaría · 6. Incertidumbre (baja/media/alta).

Guarda el acta en `data/informes/comite-AAAA-MM-DD.md` (no se sube a GitHub). Las propuestas solo se convierten en
órdenes si el titular lo pide: `python scripts/rim_cli.py proponer-orden …` crea una propuesta pendiente de su aprobación,
y la ejecución la hace él en su banco o bróker.
