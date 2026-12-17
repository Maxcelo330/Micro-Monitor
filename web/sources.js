// The inbox contains original evidence; it is not a confirmed deviation.
const sourceSection = document.createElement('section');
sourceSection.innerHTML = '<div class="eyebrow">EVIDENCIA ORIGINAL</div><h2>Fuentes pendientes de revisar</h2><p class="hint">Correos y exportaciones de chat conservan su texto original y las imágenes disponibles. Revisa la fuente antes de registrar un desvío o saneamiento.</p><div id="source-list">Cargando…</div>';
document.querySelector('main').prepend(sourceSection);
const importer=document.createElement('div');
importer.innerHTML='<label>Importar correos (.eml) o el chat de Saneamientos (.txt, .zip)<input type="file" multiple accept=".eml,.txt,.zip"></label><button type="button">Importar archivos</button><p role="status" class="hint">Solo se aceptan correos que coincidan con el remitente configurado.</p>';
sourceSection.querySelector('#source-list').before(importer);
importer.querySelector('button').onclick=async function(){
  const input=importer.querySelector('input'), note=importer.querySelector('p');
  if(!input.files.length){note.textContent='Selecciona al menos un archivo.';return;}
  this.disabled=true;
  let queued=0, failed=0;
  for(const file of input.files){
    try{
      const ext=file.name.split('.').pop().toLowerCase();
      if(!['eml','txt','zip'].includes(ext))throw Error();
      const response=await fetch('/api/exports/'+ext,{method:'POST',headers:{'X-Micro-Monitor':'export'},body:file});
      if(!response.ok)throw Error();
      queued++;
    }catch{failed++;}
  }
  note.textContent='En cola: '+queued+'. Fallos de carga: '+failed+'. Revisa las fuentes y el registro de errores en unos segundos.';
  input.value='';this.disabled=false;
  setTimeout(refreshSources,7500);
};
async function refreshSources() {
  const host = document.getElementById('source-list');
  if (host.querySelector('details[open]')) return;
  try {
    const response = await fetch('/api/sources', {cache:'no-store'});
    if (!response.ok) throw new Error('No disponible');
    const rows = await response.json();
    if (!rows.length) { host.textContent = 'Todavía no hay fuentes importadas.'; return; }
    // Keep expanded items open during refresh.
    const openIds = new Set([...host.querySelectorAll('details[open]')].map(x => x.dataset.id));
    host.replaceChildren();
    for (const row of rows) {
      const details = document.createElement('details'); details.className='record'; details.dataset.id=row.id; details.open=openIds.has(row.id);
      const summary = document.createElement('summary'); summary.textContent=(row.type || 'Fuente')+' · '+(row.subject || 'Sin asunto')+(row.received_at ? ' · '+row.received_at : ''); details.append(summary);
      if(row.sender_name||row.sender_address){
        const from=document.createElement('p');from.textContent='De: '+[row.sender_name,row.sender_address].filter(Boolean).join(' · ');details.append(from);
      }
      const text = document.createElement('pre'); text.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;font:inherit'; text.textContent=row.body || 'Sin texto'; details.append(text);
      if(row.type==='Exportación WhatsApp'){
        const browse=document.createElement('button');browse.type='button';browse.textContent='Revisar mensajes por separado';details.append(browse);
        const viewer=document.createElement('div');details.append(viewer);let offset=0;
        async function showMessages(){
          viewer.textContent='Cargando fragmentos…';
          try{
            const response=await fetch('/api/sources/'+encodeURIComponent(row.id)+'/messages?offset='+offset+'&limit=20');if(!response.ok)throw Error();const page=await response.json();viewer.replaceChildren();
            const tip=document.createElement('p');tip.className='hint';tip.textContent='Fragmentos detectados automáticamente; coteja cada uno con el chat completo. Fechas y remitentes no se interpretan.';viewer.append(tip);
            for(const message of page.messages){
              const article=document.createElement('article');article.className='record';const title=document.createElement('strong');title.textContent='Fragmento '+(message.index+1);article.append(title);
              const content=document.createElement('pre');content.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;font:inherit';content.textContent=message.text;article.append(content);
              const save=document.createElement('button');save.type='button';save.textContent='Registrar este fragmento';
              save.onclick=()=>{const form=document.getElementById('recordForm');form.reset();form.elements.type.value='Saneamiento';form.elements.source.value='Exportación WhatsApp · '+row.id+' · fragmento '+(message.index+1);form.elements.subject.value=row.subject||'';if(message.text.length<=4000)form.elements.evidence.value=message.text;const previous=document.getElementById('suggestions');if(previous)previous.remove();document.getElementById('formError').textContent=message.text.length>4000?'El fragmento supera 4000 caracteres; revisa el texto completo en la fuente.':'';document.getElementById('form').showModal();};article.append(save);viewer.append(article);
            }
            if(offset>0){const previous=document.createElement('button');previous.type='button';previous.textContent='Anteriores';previous.onclick=()=>{offset=Math.max(0,offset-20);showMessages()};viewer.append(previous)}
            if(offset+page.messages.length<page.total){const next=document.createElement('button');next.type='button';next.textContent='Siguientes';next.onclick=()=>{offset+=20;showMessages()};viewer.append(next)}
          }catch{viewer.textContent='No se pudieron mostrar los fragmentos.'}
        }
        browse.onclick=()=>{offset=0;showMessages()};
      }
      for (const name of row.attachments || []) {
        const link = document.createElement('a'); link.href='/api/sources/'+encodeURIComponent(row.id)+'/images/'+encodeURIComponent(name); link.target='_blank'; link.rel='noopener'; link.textContent='Ver imagen: '+name; link.style.display='block'; details.append(link);
        if (row.ocr && Object.hasOwn(row.ocr, name)) {
          const label = document.createElement('p'); label.className='verify'; label.textContent='Texto OCR pendiente de verificar con la imagen:'; details.append(label);
          const ocr = document.createElement('pre'); ocr.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;font:inherit'; ocr.textContent=row.ocr[name] || '(No se reconoció texto)'; details.append(ocr);
        }
      }
      const capture = document.createElement('button'); capture.type='button'; capture.textContent='Registrar a partir de esta fuente';
      capture.onclick=async()=>{
        const form=document.getElementById('recordForm'); form.reset(); form.elements.source.value=(row.type||'Fuente')+' · '+row.id; form.elements.subject.value=row.subject||''; document.getElementById('formError').textContent='';
        let box=document.getElementById('suggestions');
        if(!box){box=document.createElement('section');box.id='suggestions';form.querySelector('.formgrid').before(box)}
        box.textContent='Buscando campos explícitos en esta fuente…';
        document.getElementById('form').showModal();
        try{
          const res=await fetch('/api/sources/'+encodeURIComponent(row.id)+'/suggestions');if(!res.ok)throw Error();const data=await res.json();
          if(form.elements.source.value!==(row.type||'Fuente')+' · '+row.id)return;
          box.replaceChildren();const note=document.createElement('p');note.className='hint';note.textContent=data.message;box.append(note);
          const names={equipment:'Equipo',point:'Punto',result:'Resultado',person:'Responsable',action:'Acción',activity:'Actividad',sampled_at:'Fecha y hora de muestreo',result_date:'Fecha del resultado'};
          if(!Object.keys(data.fields).length){const p=document.createElement('p');p.textContent='No hay sugerencias disponibles; revisa la fuente.';box.append(p)}
          for(const [key,field] of Object.entries(data.fields)){
            const block=document.createElement('div');block.className='record';
            const heading=document.createElement('strong');heading.textContent=(names[key]||key)+(field.ambiguous?' · valores diferentes, revisar':' · sugerido');block.append(heading);
            for(const evidence of field.evidence){const p=document.createElement('p');p.className='muted';p.textContent=evidence.origin+': '+evidence.excerpt;block.append(p)}
            if(!field.ambiguous && form.elements[key]){const button=document.createElement('button');button.type='button';button.textContent='Usar este valor';button.onclick=()=>{form.elements[key].value=field.value;button.textContent='Valor copiado; verifica';};block.append(button)}
            box.append(block);
          }
        }catch{box.textContent='No se pudieron obtener sugerencias. Revisa la fuente manualmente.'}
      };
      details.append(capture);
      host.append(details);
    }
  } catch { host.textContent='No se pudo consultar la bandeja de fuentes.'; }
}
refreshSources(); setInterval(refreshSources, 15000);
