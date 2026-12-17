# Micro Monitor

## Instalación en el celular y alertas

La demo de `docs/` es instalable desde GitHub Pages: pulse **Instalar aplicación** o, en iPhone, use Compartir → Añadir a pantalla de inicio. Es una demo ficticia sin acceso a la base local. El panel privado sigue ejecutándose en el PC; para verlo desde el celular se necesita configurar acceso privado autenticado. Instalar la demo no activa alertas. El panel privado incluye una implementación preparada de Web Push, pero no hay teléfono suscrito ni entrega real verificada. Una llamada requiere además un proveedor de telefonía y sus permisos/costos. El sonido depende de los ajustes del dispositivo y no se garantiza que anule el modo silencio.

Para activar Web Push, primero configure el acceso privado al panel con HTTPS y autenticación; no exponga el servidor directamente a Internet. Abra esa dirección privada en el teléfono y, en iPhone, añada la aplicación a la pantalla de inicio. En el panel privado pulse **Activar avisos**, conceda el permiso y luego pulse **Enviar aviso de prueba**; compruebe que el aviso llegue. El aviso es genérico y no incluye detalles laborales; el texto original permanece en el panel. Se programa una alerta cuando se incorpora una fuente o un desvío nuevo. Es una novedad para revisar, no prueba que exista un desvío. Las entregas fallidas se reintentan mientras el servicio funciona; la aceptación por el servicio push no garantiza que el teléfono la muestre o emita sonido. La base de suscripciones y claves se guarda en `private/`; perder la clave requiere volver a suscribir los dispositivos. La entrega real y el acceso privado aún no están configurados ni probados.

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

### Captura local desde Outlook clásico (preparación)

El recolector opcional `connectors/outlook.py` usa Outlook Object Model con el usuario Windows actual. Guarda texto y archivos de imagen en `private/sources/`, y muestra los correos en **Fuentes pendientes de revisar**. No interpreta automáticamente las imágenes, ni registra resultados microbiológicos confirmados. No elimina ni marca correos como leídos. La captura requiere Outlook clásico, un perfil autorizado y una carpeta que se pueda acceder. El nuevo Outlook no proporciona este modelo COM. No ha sido probado con el buzón laboral.

1. Ejecute `./scripts/install.ps1`; en Windows instala también el componente `pywin32` requerido para Outlook clásico.
2. Con Outlook clásico abierto y conectado, en el panel local abra **Configurar correo de Outlook clásico**. Use **Buscar buzones abiertos** y seleccione el autorizado; después use **Buscar carpetas del buzón**. Estos botones solo enumeran nombres de buzones y carpetas, no leen mensajes. También puede escribir los nombres y usar `/` entre subcarpetas. El filtro inicial **Analista Microbiología** compara el nombre completo sin distinguir tildes ni mayúsculas. Si conoce la dirección SMTP, úsela para evitar homónimos. Con remitente se ignoran las palabras clave y se incluyen todos sus mensajes en la carpeta seleccionada, incluso sin asunto o texto. Para buscar por palabras, vacíe el remitente. Después active la lectura y guarde únicamente cuando haya seleccionado la fuente autorizada. El formulario guarda la configuración en `private/outlook.json` sin solicitar contraseñas. También puede crear ese archivo a partir de `config/outlook.example.json`.
3. Abra Outlook clásico con el perfil autorizado e inicie Micro Monitor con `./scripts/start.ps1`. Mientras el servicio esté en ejecución, el recolector integrado examina la carpeta cada 60 segundos y recupera correo anterior y nuevo que coincida. Un correo ya guardado no se duplica; no sincroniza cambios posteriores a correos ya capturados. El estado aparece en **Estado de integraciones y errores**. Al detenerse el servicio, la captura se detiene; los errores del proceso quedan en `private/service-error.log`.

Si cambia o desactiva la configuración mientras hay una lectura en curso, esa lectura puede terminar con la configuración anterior. El estado del panel no la presenta como lectura exitosa de la nueva configuración; espere a la siguiente revisión para confirmarla.
4. Abra el panel local y revise **Fuentes pendientes de revisar** y sus imágenes. El horario de recepción no es fecha de muestreo y no se rellena como tal.

Por defecto, las palabras de `keywords` se buscan en asunto, cuerpo y nombres de adjuntos; esto puede pasar por alto informes cuyo contenido relevante solo aparece dentro de una imagen. Para una carpeta dedicada exclusivamente a los reportes autorizados, puede establecer `"capture_all": true` y seleccionar esa carpeta: se importarán todos sus correos anteriores y nuevos, incluso si el asunto y el cuerpo no contienen palabras clave. No habilite esa opción en una carpeta con correo ajeno al alcance deseado. En ambos modos las imágenes requieren revisión; no se garantiza cubrir informes que se encuentren en otras carpetas o solo en formatos de adjunto aún no admitidos.

Al seleccionar **Registrar a partir de esta fuente**, el panel busca campos expresamente rotulados como `Equipo:`, `Punto:`, `Resultado:`, `Responsable:` o `Fecha de muestreo:` en el correo y en el texto OCR. Puede copiar cada sugerencia al formulario después de examinar su línea de origen. Los valores distintos para un mismo campo se muestran como ambiguos y no se copian. Las fechas solo se proponen si tienen formato ISO explícito; la hora de muestreo no se inventa. Las sugerencias pueden contener errores, especialmente por OCR, y requieren cotejo con la fuente original. No se extraen campos automáticamente de una exportación de grupo completa, porque podría mezclar mensajes diferentes.

### Entrada privada de archivos

En **Fuentes pendientes de revisar** elija varios archivos y pulse **Importar archivos**, o copie los archivos terminados en `private/inbox`. Use solo exportaciones del grupo de Saneamientos (.txt o .zip) y correos Outlook (.eml de hasta 64 MB). El filtro de remitente de Outlook se aplica a EML incluso con la conexión desactivada. La identidad indicada en From no acredita autenticidad. Se conserva el original y se extraen texto e imágenes incrustadas o adjuntas compatibles. No se descargan imágenes remotas. Los originales quedan en `private/procesados` o `private/revisar` si fallan o no coinciden. Para reintentar, vuelva a copiarlos a la entrada. La importación de archivos idénticos no duplica fuentes. Una copia EML y su versión COM pueden aparecer por separado. Esta opción necesita exportar los archivos de origen cada vez.

### Importación de una exportación de WhatsApp

Como entrada manual, exporte desde WhatsApp el chat del grupo, con archivos multimedia si corresponde, y copie el TXT o ZIP a una ubicación privada del equipo. Ejecute, reemplazando la ruta y el nombre del grupo:

```powershell
.\.venv\Scripts\python.exe -m connectors.whatsapp "C:\ruta\chat.zip" --group "Saneamientos"
```

El panel presenta el texto original completo y las imágenes incluidas en **Fuentes pendientes de revisar**. El botón **Revisar mensajes por separado** divide formatos habituales de Android y iPhone en fragmentos y permite registrar uno como saneamiento con la referencia a la exportación y al fragmento. La división puede fallar en formatos diferentes: coteje siempre con el texto completo. Las fechas permanecen en el formato original; no se infieren fechas, puntos ni responsables. Los archivos de imagen quedan en `private/sources/`. El ZIP se lee sin extraer rutas externas; solo se aceptan un TXT y hasta 500 MB de contenido total, y cada imagen admite hasta 30 MB. Un TXT no incluye imágenes. La importación no captura automáticamente mensajes nuevos: hay que exportar otra vez. Se evita duplicar una exportación idéntica, pero dos exportaciones que se solapan pueden repetir mensajes y no se vinculan sus imágenes con mensajes individuales. Otros tipos de archivo adjunto, como audio y PDF, aún no se importan. WhatsApp puede limitar los elementos que incluye en una exportación. No se ha probado con el grupo laboral.

El trabajo con WhatsApp de grupo personal necesita una vía autorizada adicional; este recolector no se conecta a WhatsApp. No hay llamadas ni acceso privado móvil configurados por estas instrucciones.

### Lectura local de imágenes (OCR opcional)

El procesador `connectors/ocr.py` utiliza Tesseract instalado en el equipo, con el paquete de idioma español (`spa`). En esta computadora se instaló Tesseract; los modelos de idioma están fuera de Git en `private/tessdata`. En otra máquina instale Tesseract y el idioma español. El servicio procesa las imágenes existentes y nuevas aproximadamente cada minuto mientras Micro Monitor está ejecutándose. La salida se guarda junto a la evidencia dentro de `private/sources/` y aparece en el panel. Revise el texto contra cada imagen: el OCR puede confundir cifras, fechas, unidades y nombres. El programa no convierte el texto en un resultado confirmado ni rellena campos por su cuenta. Si el ejecutable no está en PATH o en `C:\Program Files\Tesseract-OCR`, establezca la variable `MICRO_MONITOR_TESSERACT` con la ruta al ejecutable. La captura real y OCR de documentos laborales no se han probado.

**No hay conexiones activas a Outlook ni WhatsApp.** Outlook clásico está instalado y el recolector está preparado, pero el buzón y la carpeta aún no están configurados. La importación de WhatsApp descrita arriba es manual. El panel no puede enterarse por sí mismo de nuevos mensajes de WhatsApp sin una fuente de eventos autorizada.

- **Outlook / Microsoft Graph:** opción recomendada para detectar correo nuevo con autorización del administrador/usuario y permisos Graph aprobados. Requiere registrar una aplicación Entra, consentimiento, credenciales guardadas localmente y definir buzón/filtros. No implementado ni probado. Outlook clásico puede automatizarse con Outlook Object Model si está instalado y permitido por políticas; no se asume que existe.
- **WhatsApp:** WhatsApp Business Platform/Cloud API requiere cuenta de negocio y webhooks; no proporciona escucha oficial general de grupos personales ni historial de WhatsApp Web. Para grupos de trabajo personales no hay integración disponible aquí. No se leen cookies, tokens o sesiones del navegador.
- Para avisos en el celular se necesita configurar las fuentes, acceso privado HTTPS y la suscripción Web Push; la entrega aún no se ha probado en un teléfono.

## Acceso desde celular

Por defecto solo escucha `127.0.0.1`, seguro para el equipo pero inaccesible desde el móvil. Tailscale Serve es una opción de acceso privado con HTTPS para dispositivos autorizados de una misma red Tailscale. Tailscale no está instalado ni configurado en esta computadora. Si su organización permite utilizarlo:

1. Instale Tailscale en Windows y en el teléfono e inicie sesión en una red privada autorizada para ambos dispositivos. Compruebe sus reglas de acceso: cualquier dispositivo permitido por ellas podría acceder a la información del panel; la aplicación no tiene un inicio de sesión adicional.
2. Con Micro Monitor ejecutándose en `127.0.0.1:8765`, ejecute `tailscale serve 8765` en una terminal. Complete la habilitación de HTTPS si Tailscale la solicita. Este comando mantiene la publicación mientras la terminal permanezca abierta.
3. En el teléfono, con Tailscale conectado, abra la dirección `https://...ts.net` que muestre el comando. Pruebe el panel y después las alertas. No use `tailscale funnel`, que publica el servicio en Internet.

No exponga el puerto directamente a Internet ni use GitHub Pages para datos reales. La carpeta `docs/` contiene solo demo ficticia para Pages. El acceso privado todavía no se ha configurado ni probado en esta computadora.

## Ejecutar y mantener

- Instalar: `./scripts/install.ps1`
- Iniciar: `./scripts/start.ps1`
- Detener: `./scripts/stop.ps1`
- Verificar pruebas: `python -m unittest discover -s tests`
- Inicio automático: `./scripts/register-task.ps1` ofrece crear una tarea de inicio de sesión. No se registra automáticamente; ejecute el script solo si decide activarlo. Para quitarla: `Unregister-ScheduledTask -TaskName MicroMonitor -Confirm:$false`.

Copiar el repositorio en otra máquina: `git clone <URL>` y luego los pasos de inicio rápido. Actualizar: `git pull`; publicar cambios: configure remoto con `git remote add origin <URL>` y suba con `git push -u origin main`. Revise `git status` y el diff antes de hacer commit/push. No se configuró remoto ni se publicó nada en este trabajo.

## GitHub Pages

Configure Pages para publicar la carpeta `/docs` de la rama principal. El demo es estático y ficticio; no contiene ni se conecta a la base local. No coloque correos, mensajes, capturas ni datos de producción en el repositorio.
