self.addEventListener('push', event => {
  let message = {title:'Micro Monitor', body:'Hay una novedad para revisar en el panel privado.'};
  try { if (event.data) message = event.data.json(); } catch (_) {}
  event.waitUntil(self.registration.showNotification(message.title || 'Micro Monitor', {
    body: message.body || 'Hay una novedad para revisar en el panel privado.',
    icon: '/assets/icon-192.png', tag: 'micro-monitor', renotify: true
  }));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil(clients.openWindow('/'));
});
