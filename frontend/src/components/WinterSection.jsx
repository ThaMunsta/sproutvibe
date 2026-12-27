import { useState } from 'react'
import { setWinter } from '../api/auth'
import { useAuth } from '../hooks/useAuth'

const WINTERS = { off: 'Off', north: 'November to February', south: 'May to August' }

export default function WinterSection() {
  const { user, signIn } = useAuth()
  const [saving, setSaving] = useState(false)
  const [status, setStatus] = useState(null) // 'saved' | 'error'

  const handleChange = async (e) => {
    setSaving(true)
    setStatus(null)
    try {
      signIn(localStorage.getItem('token'), await setWinter(e.target.value))
      setStatus('saved')
    } catch {
      setStatus('error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 p-5">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex-1 min-w-48">
          <label htmlFor="winter" className="font-semibold text-gray-900 dark:text-gray-100">Winter mode</label>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
            Longer between waterings and no feeding in these months. You can change it for each task.
          </p>
        </div>
        <select id="winter" value={user?.winter || 'off'} disabled={saving} onChange={handleChange}
          className="border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-2 text-sm bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 disabled:opacity-60">
          {Object.entries(WINTERS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </div>
      {status === 'saved' && <p role="status" className="text-sm text-green-600 mt-2">✓ Saved. Due dates are up to date.</p>}
      {status === 'error' && <p role="alert" className="text-sm text-red-500 mt-2">✗ Failed to save.</p>}
    </div>
  )
}
