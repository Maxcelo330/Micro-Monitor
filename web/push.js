const pushStatus = document.getElementById('push-status');
function decodeKey(key) {
  const raw = atob((key + '='.repeat((4 - key.length % 4) % 4)).replace(/-/g, '+').replace(/_/g, '/'));
  return Uint8Array.from(raw, c => c.charCodeAt(0));
}
async function registration() {
  if (!window.isSecureContext || !('serviceWorker' in navigator) || !('PushManager' in window)) throw Error('Se necesita HTTPS privado y un navegador compatible. En iPhone añade primero la app a la pantalla de inicio.');
  await navigator.serviceWorker.register('/sw.js');
  return navigator.serviceWorker.ready;
}
document.getElementById('push-enable').onclick = async () => {
  try {
    const reg = await registration();
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') throw Error('El teléfono no autorizó las notificaciones.');
    const response = await fetch('/api/push/key');
    if (!response.ok) throw Error('No se pudo obtener la clave de suscripción.');
    const {public_key} = await response.json();
    const sub = await reg.pushManager.getSubscription() || await reg.pushManager.subscribe({userVisibleOnly:true, applicationServerKey:decodeKey(public_key)});
    const saved = await fetch('/api/push/subscribe', {method:'POST', headers:{'Content-Type':'application/json','X-Micro-Monitor':'push'},body:JSON.stringify(sub)});
    if (!saved.ok) throw Error('El servidor no pudo guardar la suscripción.');
    pushStatus.textContent='Avisos registrados. Envía un aviso de prueba y verifica si llega.';
  } catch(e) { pushStatus.textContent=e.message; }
};
document.getElementById('push-test').onclick = async () => {
  try {
    const res=await fetch('/api/push/test',{method:'POST',headers:{'X-Micro-Monitor':'push'}}); const data=await res.json();
    if(!res.ok) throw Error(data.detail||'No se pudo programar la prueba.');
    pushStatus.textContent='Prueba en cola para los dispositivos registrados. Comprueba que llegue al teléfono.';
  } catch(e) { pushStatus.textContent=e.message; }
};
document.getElementById('push-disable').onclick = async () => {
  try {
    const reg=await registration(), sub=await reg.pushManager.getSubscription();
    if(sub){const res=await fetch('/api/push/unsubscribe',{method:'POST',headers:{'Content-Type':'application/json','X-Micro-Monitor':'push'},body:JSON.stringify(sub)});if(!res.ok) throw Error('No se pudo eliminar la suscripción en el servidor.'); await sub.unsubscribe();}
    pushStatus.textContent='Avisos desactivados en este dispositivo.';
  } catch(e) {pushStatus.textContent=e.message;}
};
