const trackingDialog=document.createElement('dialog');
trackingDialog.innerHTML=`<form id="tracking-form"><button type="button" id="tracking-close" class="x">×</button><div class="eyebrow">SEGUIMIENTO</div><h2>Actualizar registro</h2><p id="tracking-point"></p><label>Estado<select name="status"><option>Pendiente</option><option>En seguimiento</option><option>Realizado</option><option>Cerrado</option></select></label><label>Acción informada<textarea name="action" maxlength="4000"></textarea></label><label class="check"><input name="confirmed" type="checkbox"> Información verificada</label><button type="submit">Guardar seguimiento</button><p id="tracking-error" role="alert"></p><details><summary>Historial de cambios</summary><div id="tracking-history"></div></details></form>`;
document.body.append(trackingDialog);
let trackingRecord=null;
document.getElementById('tracking-close').onclick=()=>trackingDialog.close();
document.getElementById('list').addEventListener('click',async event=>{
  if(!event.target.classList.contains('track'))return;
  const item=records.find(x=>x.id===event.target.closest('.record').dataset.id); if(!item)return;
  trackingRecord=item;
  const form=document.getElementById('tracking-form');form.elements.status.value=item.status;form.elements.action.value=item.action||'';form.elements.confirmed.checked=!!item.confirmed;
  document.getElementById('tracking-point').textContent=(item.equipment||'Equipo sin informar')+' · '+item.point;
  document.getElementById('tracking-error').textContent='';
  const history=document.getElementById('tracking-history');history.textContent='Cargando…';
  trackingDialog.showModal();
  try{const response=await fetch('/api/records/'+encodeURIComponent(item.id)+'/history');if(!response.ok)throw Error();const rows=await response.json();history.replaceChildren();if(!rows.length)history.textContent='Sin cambios registrados.';for(const row of rows){const p=document.createElement('p');p.className='muted';p.textContent=new Date(row.changed_at).toLocaleString()+' · Estado: '+row.before.status+' → '+row.after.status+' · '+(row.after.confirmed?'verificado':'por verificar')+' · Acción: '+(row.after.action||'sin informar');history.append(p)}}catch{history.textContent='No se pudo cargar el historial.'}
});
document.getElementById('tracking-form').onsubmit=async event=>{
  event.preventDefault(); if(!trackingRecord)return;
  const form=event.target; const body={version:trackingRecord.version,status:form.elements.status.value,action:form.elements.action.value,confirmed:form.elements.confirmed.checked};
  try{const response=await fetch('/api/records/'+encodeURIComponent(trackingRecord.id),{method:'PATCH',headers:{'Content-Type':'application/json','X-Micro-Monitor':'update'},body:JSON.stringify(body)});const result=await response.json();if(!response.ok)throw Error(result.detail||'No se pudo actualizar');trackingDialog.close();await refresh()}catch(error){document.getElementById('tracking-error').textContent=error.message}
};
