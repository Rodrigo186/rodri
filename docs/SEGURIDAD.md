# Seguridad y privacidad

## Medidas implantadas (verificadas con tests)
- **Solo localhost**: el servidor escucha en `127.0.0.1:8765`; se rechazan cabeceras `Host` distintas de
  `127.0.0.1`/`localhost` (protección frente a DNS rebinding).
- **Autenticación**: un único titular; contraseña con scrypt (≥ 12 caracteres); bloqueo de 15 min tras 5 intentos;
  cookie de sesión `HttpOnly`, `SameSite=Strict`, caducidad 12 h; token CSRF en toda petición que modifica datos.
- **Cabeceras**: CSP estricta (sin recursos externos; todo el JavaScript y las fuentes están en el proyecto),
  `X-Frame-Options: DENY`, `no-store`. Sin documentación pública de la API (`/docs` desactivado).
- **Órdenes**: doble confirmación (contraseña + frase), límites, bloqueo de duplicados, saldo sin apalancamiento,
  caducidad, revalidación de precio, modo solo lectura y parada de emergencia (desactivarla exige contraseña).
- **Auditoría**: registro encadenado con SHA-256; cualquier alteración se detecta en el diagnóstico.
- **Contenido externo**: noticias, webs y CSV se limpian, se marcan como `DATO_EXTERNO` al pasarlos a la IA y se
  detectan patrones de inyección de instrucciones («ignora las instrucciones…»), que se marcan y no se usan.
- **IA**: Claude Code se invoca sin herramientas (o solo lectura si lo activas) y sin `ANTHROPIC_API_KEY`.
- **Mínimo privilegio**: no requiere administrador; todo vive en la carpeta del proyecto; no se guardan claves de
  bróker (no hay integración automática). Telemetría de FastAPI/OpenTelemetry desactivada.
- **Git**: `data/`, `backups/`, `logs/`, `.env`, `*.db` y `secrets*` están en `.gitignore`.

## Dependencias
Versiones fijadas en `requirements.txt`. Auditoría: `python scripts/audit_deps.py` (usa `pip-audit`, gratuito).

## Recomendaciones para el titular
- Contraseña única y gestor de contraseñas. Bloqueo de pantalla de Windows y BitLocker.
- No compartas la carpeta `data\` ni `backups\`. Copia `backups\` a un disco externo.
- No abras el puerto 8765 en el router ni uses `tailscale funnel`.

## Contraseña olvidada
Con la aplicación detenida: `.venv\Scripts\python scripts\restablecer_titular.py` (escribe RESTABLECER).
Borra solo el usuario y sus sesiones; la cartera se conserva y el hecho queda en la auditoría.
