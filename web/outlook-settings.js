const outlookPanel=document.createElement('section');
outlookPanel.innerHTML=`<details><summary>Configurar correo de Outlook clásico</summary>
<p class="hint">Abre Outlook clásico con el buzón autorizado. Copia los nombres tal como se ven en Outlook; no se necesita contraseña. Los correos y adjuntos se guardan en esta computadora.</p>
<form id="outlook-form"><div class="formgrid">
<label>Buzón<input name="mailbox" maxlength="300" placeholder="Nombre exacto del buzón"></label>
<label>Carpeta y subcarpetas<input name="folder" placeholder="Bandeja de entrada / Microbiología"></label>
<div><button type="button" id="find-mailboxes">Buscar buzones abiertos</button><select id="found-mailboxes" aria-label="Buzones encontrados"><option value="">Selecciona un buzón</option></select></div>
<div><button type="button" id="find-folders">Buscar carpetas del buzón</button><select id="found-folders" aria-label="Carpetas encontradas"><option value="">Selecciona una carpeta</option></select></div>
<label class="wide">Remitente (nombre completo o correo exacto)<input name="sender" maxlength="300" placeholder="Analista Microbiología"></label>
<p class="hint wide">Con remitente se importan todos sus correos de la carpeta, incluso si solo contienen imágenes. Para distinguir homónimos usa la dirección exacta.</p>
<label class="wide">Palabras para identificar reportes, separadas por comas<input name="keywords" placeholder="microbiología, análisis"></label>
<label>Revisar cada (segundos)<input name="interval_seconds" type="number" min="30" max="3600" value="60"></label></div>
<label class="check"><input type="checkbox" name="capture_all"> Importar todos los correos de esta carpeta</label>
<p class="hint">Marca esta opción solo si la carpeta está dedicada a los reportes autorizados: incluye correos anteriores y nuevos, incluso cuando el texto relevante está solo en una imagen.</p>
<label class="check"><input type="checkbox" name="enabled"> Activar lectura de esta carpeta</label>
<button type="submit">Guardar configuración</button><p id="outlook-settings-result" role="status"></p></form></details>`;
document.querySelector('main').append(outlookPanel);
const outlookForm=document.getElementById('outlook-form'), outlookResult=document.getElementById('outlook-settings-result');
let chosenFolder=null;
function senderMode(){
  const active=!!outlookForm.elements.sender.value.trim();
  for(const key of ['keywords','capture_all']) outlookForm.elements[key].disabled=active;
}
outlookForm.elements.sender.oninput=senderMode;
async function discoverOutlook(mailbox){
  const response=await fetch('/api/outlook/discover',{method:'POST',headers:{'Content-Type':'application/json','X-Micro-Monitor':'outlook-settings'},body:JSON.stringify({mailbox})});
  const result=await response.json();if(!response.ok)throw Error(result.detail||'No se pudo consultar Outlook.');return result;
}
document.getElementById('find-mailboxes').onclick=async()=>{
  outlookResult.textContent='Buscando buzones en Outlook clásico…';
  try{const data=await discoverOutlook(null),select=document.getElementById('found-mailboxes');select.replaceChildren(new Option('Selecciona un buzón',''));for(const name of data.mailboxes)select.add(new Option(name,name));outlookResult.textContent=data.mailboxes.length?'Selecciona el buzón autorizado.':'No se encontraron buzones.';}
  catch(error){outlookResult.textContent=error.message;}
};
document.getElementById('found-mailboxes').onchange=event=>{if(event.target.value){outlookForm.elements.mailbox.value=event.target.value;chosenFolder=null;outlookForm.elements.folder.value='';}};
outlookForm.elements.mailbox.addEventListener('input',()=>{chosenFolder=null;});
document.getElementById('find-folders').onclick=async()=>{
  const mailbox=outlookForm.elements.mailbox.value.trim();if(!mailbox){outlookResult.textContent='Selecciona primero el buzón.';return;}
  outlookResult.textContent='Buscando carpetas…';
  try{const data=await discoverOutlook(mailbox),select=document.getElementById('found-folders');select.replaceChildren(new Option('Selecciona una carpeta',''));for(const path of data.folders){const name=path.join(' / ');select.add(new Option(name,JSON.stringify(path)));}outlookResult.textContent=data.truncated?'Se muestra una parte de las carpetas; también puedes escribir la ruta.':'Selecciona la carpeta autorizada.';}
  catch(error){outlookResult.textContent=error.message;}
};
document.getElementById('found-folders').onchange=event=>{if(event.target.value){chosenFolder=JSON.parse(event.target.value);outlookForm.elements.folder.value=chosenFolder.join(' / ');}};
outlookForm.elements.folder.addEventListener('input',()=>{chosenFolder=null;});
async function loadOutlookSettings(){
  try{const response=await fetch('/api/outlook/settings',{cache:'no-store'});if(!response.ok)throw Error();const data=await response.json();outlookForm.elements.sender.value=data.sender||'';senderMode();outlookForm.elements.mailbox.value=data.mailbox;chosenFolder=data.folder.length?data.folder:null;outlookForm.elements.folder.value=data.folder.join(' / ');outlookForm.elements.keywords.value=data.keywords.join(', ');outlookForm.elements.capture_all.checked=data.capture_all;outlookForm.elements.enabled.checked=data.enabled;outlookForm.elements.interval_seconds.value=data.interval_seconds;}
  catch{outlookResult.textContent='No se pudo cargar la configuración.'}
}
outlookForm.onsubmit=async event=>{
  event.preventDefault();outlookResult.textContent='Guardando…';
  const data={sender:outlookForm.elements.sender.value.trim(),mailbox:outlookForm.elements.mailbox.value,folder:chosenFolder||outlookForm.elements.folder.value.split('/').map(x=>x.trim()).filter(Boolean),keywords:outlookForm.elements.keywords.value.split(',').map(x=>x.trim()).filter(Boolean),capture_all:outlookForm.elements.capture_all.checked,enabled:outlookForm.elements.enabled.checked,interval_seconds:Number(outlookForm.elements.interval_seconds.value)};
  try{const response=await fetch('/api/outlook/settings',{method:'PUT',headers:{'Content-Type':'application/json','X-Micro-Monitor':'outlook-settings'},body:JSON.stringify(data)});const result=await response.json();if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'Revisa los campos indicados.');outlookResult.textContent=data.enabled?'Guardado. Revisa el estado del conector; la primera lectura puede tardar un minuto.':'Configuración guardada con la lectura desactivada.';}
  catch(error){outlookResult.textContent=error.message||'No se pudo guardar.'}
};
loadOutlookSettings();
