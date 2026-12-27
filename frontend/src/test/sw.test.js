import { describe, it, expect, beforeEach, vi } from 'vitest'

vi.mock('workbox-precaching', () => ({ precacheAndRoute: vi.fn(), cleanupOutdatedCaches: vi.fn() }))

const handlers = {}
let shown, windows, opened

// Loads the real service worker against a stand-in for its global scope.
beforeEach(async () => {
  shown = []
  windows = []
  opened = []
  vi.stubGlobal('self', {
    addEventListener: (type, fn) => { handlers[type] = fn },
    registration: { showNotification: (title, options) => { shown.push({ title, ...options }) } },
    clients: {
      matchAll: async () => windows,
      openWindow: async (url) => { opened.push(url) },
    },
  })
  vi.resetModules()
  await import('../sw.js')
})

async function fire(type, event) {
  let work
  handlers[type]({ ...event, waitUntil: (p) => { work = p } })
  await work
}

const push = (message) => fire('push', { data: { json: () => message } })
const click = (action, data) => {
  const notification = { data, close: vi.fn() }
  return fire('notificationclick', { action, notification }).then(() => notification)
}
const reply = (body, ok = true) => vi.stubGlobal('fetch', vi.fn(async () => ({ ok, json: async () => body })))

const REMINDER = { title: '🌱 Water your Fern', body: 'Due today', url: '/plants/3', tag: 'task-9', token: 'tok',
  actions: [{ action: 'done', title: 'Done' }] }

describe('service worker notifications', () => {
  it('shows a reminder with its buttons and makes a sound', async () => {
    await push(REMINDER)
    expect(shown[0]).toMatchObject({ title: REMINDER.title, tag: 'task-9', renotify: true, actions: REMINDER.actions })
    expect(shown[0].data).toEqual({ url: '/plants/3', token: 'tok' })
    expect(shown[0]).not.toHaveProperty('silent')
  })

  it('replaces the reminder silently when somebody else did it', async () => {
    await push({ title: 'Sam took care of Fern', body: '', url: '/plants/3', tag: 'task-9', silent: true })
    expect(shown[0]).toMatchObject({ tag: 'task-9', renotify: false, silent: true })
  })

  it('still shows plain messages, which have no tag', async () => {
    await push({ title: 'Test', body: 'Hi' })
    // renotify without a tag makes showNotification throw.
    expect(shown[0]).not.toHaveProperty('renotify')
    expect(shown[0].data.url).toBe('/')
  })

  it('marks a plant done from the button without opening the app', async () => {
    reply({ status: 'ok', message: 'Fern is taken care of.' })
    const client = { postMessage: vi.fn() }
    windows = [client]
    const notification = await click('done', { url: '/plants/3', token: 'tok' })
    expect(notification.close).toHaveBeenCalled()
    const [url, options] = fetch.mock.calls[0]
    expect(url).toBe('/api/schedules/notification-action')
    expect(JSON.parse(options.body)).toEqual({ token: 'tok', action: 'done' })
    expect(client.postMessage).toHaveBeenCalledWith({ type: 'tasks-changed' })
    expect([shown, opened]).toEqual([[], []])
  })

  it('says so when somebody else already did it', async () => {
    reply({ status: 'already', message: 'Sam already took care of Fern.' })
    await click('done', { url: '/plants/3', token: 'tok' })
    expect(shown[0].title).toBe('Sam already took care of Fern.')
  })

  it.each([
    ['refused', () => reply({ detail: 'Too old' }, false)],
    ['offline', () => vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError() }))],
  ])('never fails quietly when the button is %s', async (_, arrange) => {
    arrange()
    await click('done', { url: '/plants/3', token: 'tok' })
    expect(shown[0].title).toBe("That didn't save")
    expect(shown[0].data.url).toBe('/plants/3')
  })

  it('opens the plant when the notification itself is tapped', async () => {
    await click('', { url: '/plants/3', token: 'tok' })
    expect(opened).toEqual(['/plants/3'])
  })

  it('reuses an open window, and opens a new one if that is refused', async () => {
    const client = { focus: vi.fn(), navigate: vi.fn() }
    windows = [client]
    await click('', { url: '/plants/3' })
    expect(client.navigate).toHaveBeenCalledWith('/plants/3')
    expect(opened).toEqual([])
    client.navigate.mockRejectedValue(new TypeError())
    await click('', { url: '/plants/3' })
    expect(opened).toEqual(['/plants/3'])
  })
})
