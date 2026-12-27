import { useEffect, useRef } from 'react'

// Reload when the app comes back into view, or when a notification button
// changed something. Somebody else in the household may have been busy.
export function useRefresh(load) {
  const latest = useRef(load)
  useEffect(() => { latest.current = load })

  useEffect(() => {
    // If it fails, e.g. offline, what is on screen simply stays.
    const refresh = () => Promise.resolve(latest.current()).catch(() => {})
    const onVisible = () => { if (document.visibilityState === 'visible') refresh() }
    const onMessage = (event) => { if (event.data?.type === 'tasks-changed') refresh() }
    document.addEventListener('visibilitychange', onVisible)
    navigator.serviceWorker?.addEventListener('message', onMessage)
    return () => {
      document.removeEventListener('visibilitychange', onVisible)
      navigator.serviceWorker?.removeEventListener('message', onMessage)
    }
  }, [])
}
