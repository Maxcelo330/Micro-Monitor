# Micro Monitor

## Instalación en el celular y alertas

La demo de `docs/` es instalable desde GitHub Pages: pulse **Instalar aplicación** o, en iPhone, use Compartir → Añadir a pantalla de inicio. Es una demo ficticia sin acceso a la base local. El panel privado sigue ejecutándose en el PC; para verlo desde el celular se necesita configurar acceso privado autenticado. **No hay notificaciones push, llamadas ni alarmas automáticas implementadas.** Instalar la demo no activa alertas. Para recibir avisos con la aplicación cerrada se necesita conectar una fuente autorizada, un servidor accesible de forma segura y configurar Web Push; una llamada requiere además un proveedor de telefonía y sus permisos/costos. El sonido depende de los ajustes del dispositivo y no se garantiza que anule el modo silencio.

Revise los archivos con `git status` y `git diff --cached` antes de publicar cambios. GitHub Pages solo puede publicar la demo ficticia; no suba `private/`.

Panel local para consolidar desvíos microbiológicos y saneamientos. Python + FastAPI + SQLite, interfaz adaptable a celular y una carpeta vigilada para importar archivos JSON. El sistema conserva la referencia de origen y distingue registros confirmados de pendientes de verificar.

## Inicio rápido en Windows

1. Instala Python 3.11 o superior y Git. Abre esta carpeta en VS Code.
2. En PowerShell ejecuta `./scripts/install.ps1` una vez.
3. Ejecuta `./scripts/start.ps1` y abre http://127.0.0.1:8765.
4. Carga manualmente con **Registrar** o copia JSON válidos a `private/inbox`. El servicio importa la carpeta cada tres segundos; el panel consulta cada cinco segundos.

La base persistente está en `private/micro_monitor.sqlite3`. Detén con `./scripts/stop.ps1`. En VS Code también puedes usar `python -m uvicorn monitor:app --host 127.0.0.1 --port 8765` después de instalar dependencias.

## Formato de entrada

La carpeta `private/inbox` se crea al iniciar. Cada archivo `.json` contiene un objeto o lista. Ejemplo ficticio:

```json
{
  "type": "Desvío",
  "sampled_at": "2026-12-16T09:00",
  "result_date": "2026-12-17",
  "equipment": "Llenadora ficticia 2",
  "point": "Boquilla ficticia 04",
  "result": "Resultado pendiente de verificar",
  "person": "",
  "status": "Pendiente",
  "action": "",
  "subject": "Asunto ficticio de correo",
  "source": "Correo Outlook exportado/manual",
  "confirmed": false
}
```

Para saneamiento use `"type": "Saneamiento"`, `date`, `point`, `source` y opcionalmente `equipment`, `person`, `activity`, `evidence`, `deviation_id`, `status`. Fechas ISO 8601; estados: `Pendiente`, `En seguimiento`, `Cerrado`, `Realizado`. `point`, `source` y fecha son obligatorios. Los datos desconocidos se dejan vacíos. Importación correcta elimina el archivo de entrada; errores aparecen en el panel y el archivo se conserva renombrado a `.json.error`. IDs por contenido evitan duplicados.

## Integraciones y notificaciones

**No hay conexiones activas a Outlook ni WhatsApp.** La comprobación de interfaces disponibles en esta sesión encontró herramientas de Gmail, pero no una interfaz conectada de Outlook o WhatsApp; no se solicitó acceso a esa cuenta Gmail ni se infiere que sea la cuenta laboral. Los adaptadores quedan limitados a la carpeta JSON y la carga manual. El panel no puede enterarse por sí mismo de la llegada de mensajes si no existe una fuente de eventos configurada.

- **Outlook / Microsoft Graph:** opción recomendada para detectar correo nuevo con autorización del administrador/usuario y permisos Graph aprobados. Requiere registrar una aplicación Entra, consentimiento, credenciales guardadas localmente y definir buzón/filtros. No implementado ni probado. Outlook clásico puede automatizarse con Outlook Object Model si está instalado y permitido por políticas; no se asume que existe.
- **WhatsApp:** WhatsApp Business Platform/Cloud API requiere cuenta de negocio y webhooks; no proporciona escucha oficial general de grupos personales ni historial de WhatsApp Web. Para grupos de trabajo personales no hay integración disponible aquí. No se leen cookies, tokens o sesiones del navegador.
- Para avisos inmediatos a tu celular, primero se necesita aprobar y configurar un conector que convierta eventos autorizados a JSON. La captura manual y el buzón de entrada ya funcionan. En esta versión no hay notificaciones push.

## Acceso desde celular

Por defecto solo escucha `127.0.0.1`, seguro para el equipo pero inaccesible desde el móvil. En una red privada, una opción es instalar Tailscale/WireGuard en ambos dispositivos y publicar el servicio mediante un proxy autenticado; configure firewall y TLS según su política de TI. No exponga el puerto directamente a Internet ni use GitHub Pages para datos reales. La carpeta `docs/` contiene solo demo ficticia para Pages.

## Ejecutar y mantener

- Instalar: `./scripts/install.ps1`
- Iniciar: `./scripts/start.ps1`
- Detener: `./scripts/stop.ps1`
- Verificar pruebas: `python -m unittest discover -s tests`
- Inicio automático: `./scripts/register-task.ps1` ofrece crear una tarea de inicio de sesión. No se registra automáticamente; ejecute el script solo si decide activarlo. Para quitarla: `Unregister-ScheduledTask -TaskName MicroMonitor -Confirm:$false`.

Copiar el repositorio en otra máquina: `git clone <URL>` y luego los pasos de inicio rápido. Actualizar: `git pull`; publicar cambios: configure remoto con `git remote add origin <URL>` y suba con `git push -u origin main`. Revise `git status` y el diff antes de hacer commit/push. No se configuró remoto ni se publicó nada en este trabajo.

## GitHub Pages

Configure Pages para publicar la carpeta `/docs` de la rama principal. El demo es estático y ficticio; no contiene ni se conecta a la base local. No coloque correos, mensajes, capturas ni datos de producción en el repositorio.
