import { useEffect, useRef } from 'react'

// Reload when the app comes back into view. Somebody else in the household may
// have been busy.
export function useRefresh(load) {
  const latest = useRef(load)
  useEffect(() => { latest.current = load })

  useEffect(() => {
    const onVisible = () => {
      // If it fails, e.g. offline, what is on screen simply stays.
      if (document.visibilityState === 'visible') Promise.resolve(latest.current()).catch(() => {})
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [])
}
