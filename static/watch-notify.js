'use strict';
const app = new URL('../', self.location.href);
self.addEventListener('push', event => {
  event.waitUntil((async () => {
    const sub = await self.registration.pushManager.getSubscription();
    if (!sub) return;
    const response = await fetch(new URL('api/me/watch-push', app), {
      headers: {'X-Watch-Endpoint': sub.endpoint}, credentials: 'same-origin', cache: 'no-store'
    });
    if (!response.ok || response.redirected || !(await response.json()).enabled) return;
    await self.registration.showNotification('SynthPulse', {
      body: 'Er staat een nieuwe update voor je klaar.', lang: 'nl',
      tag: 'personal-watch-updates', icon: new URL('static/synthwave-symbol.png', app).href
    });
  })());
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = new URL('watch?view=inbox', app).href;
  event.waitUntil((async () => {
    for (const tab of await self.clients.matchAll({type:'window', includeUncontrolled:true})) {
      if (tab.url === target) return tab.focus();
    }
    return self.clients.openWindow(target);
  })());
});
