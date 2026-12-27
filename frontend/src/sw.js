import { precacheAndRoute, cleanupOutdatedCaches } from 'workbox-precaching'

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))

cleanupOutdatedCaches()
precacheAndRoute(self.__WB_MANIFEST)

// What the backend sends is described in backend/core/reminders.py.
function show({ title, body, url, tag, actions, token, silent }) {
  return self.registration.showNotification(title, {
    body,
    icon: '/icon.svg',
    badge: '/icon.svg',
    data: { url: url || '/', token },
    // Buttons are ignored where they aren't supported, such as on iPhones.
    ...(actions && { actions }),
    // The same tag replaces the earlier notification. A new reminder should
    // still make a sound then, a "Sam took care of it" update should not.
    ...(tag && { tag, renotify: !silent }),
    ...(silent && { silent }),
  })
}

async function open(url) {
  const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
  for (const client of windows) {
    try {
      await client.focus()
      return await client.navigate(url)
    } catch {
      // Not ours to steer, try the next one.
    }
  }
  return self.clients.openWindow(url)
}

async function act(action, { token, url }) {
  let result
  try {
    const res = await fetch('/api/schedules/notification-action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token, action }),
    })
    result = await res.json()
    if (!res.ok) throw new Error(result.detail)
  } catch {
    return show({ title: "That didn't save", body: 'Tap to open the plant and try again.', url })
  }
  const windows = await self.clients.matchAll({ type: 'window' })
  windows.forEach(client => client.postMessage({ type: 'tasks-changed' }))
  // The notification going away is confirmation enough, unless somebody else
  // got there first.
  if (result.status === 'already') return show({ title: result.message, body: 'Nothing left for you to do.', url, silent: true })
}

self.addEventListener('push', event => {
  if (event.data) event.waitUntil(show(event.data.json()))
})

self.addEventListener('notificationclick', event => {
  event.notification.close()
  const data = event.notification.data || {}
  event.waitUntil(event.action && data.token ? act(event.action, data) : open(data.url || '/'))
})
