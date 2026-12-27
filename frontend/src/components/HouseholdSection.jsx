import { useEffect, useState } from 'react'
import { format } from 'date-fns'
import {
  cancelInvite, createInvite, getHousehold, joinHousehold, leaveHousehold, removeMember, renameHousehold,
} from '../api/household'
import { parseUtc } from '../utils/dates'

const INPUT = 'flex-1 min-w-0 border border-gray-300 dark:border-gray-600 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100'
const PRIMARY = 'shrink-0 bg-green-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50 transition-colors'
const SECONDARY = 'shrink-0 text-sm border border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300 px-3 py-1.5 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-50 transition-colors'

function Invite({ invite, onCancel, busy }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard.writeText(invite.code)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <div className="flex-1 min-w-32">
        <p className="font-mono text-gray-900 dark:text-gray-100">{invite.code}</p>
        <p className="text-xs text-gray-500 dark:text-gray-400">Works until {format(parseUtc(invite.expires_at), 'd MMM')}</p>
      </div>
      {navigator.clipboard && (
        <button onClick={copy} className={SECONDARY}>{copied ? 'Copied' : 'Copy'}</button>
      )}
      <button onClick={() => onCancel(invite)} disabled={busy} aria-label={`Cancel invite ${invite.code}`} className={SECONDARY}>Cancel</button>
    </li>
  )
}

export default function HouseholdSection() {
  const [household, setHousehold] = useState(null)
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const show = (updated) => {
    setHousehold(updated)
    setName(updated.name)
  }

  useEffect(() => {
    getHousehold().then(show).catch(() => setError('Could not load your household.'))
  }, [])

  // Runs one change, then shows the household as the server now has it.
  const change = async (action, done = '') => {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await action()
      show(await getHousehold())
      setNotice(done)
    } catch (err) {
      setError(err.response?.data?.detail || 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const handleRemove = (member) => {
    if (!confirm(`Remove ${member.name}? They lose access to these plants. Plants they added stay here.`)) return
    change(() => removeMember(member.id))
  }

  const handleLeave = () => {
    if (!confirm(`Leave ${household.name}? The plants stay here, including the ones you added.`)) return
    change(leaveHousehold, 'You left. You now have a household of your own.')
  }

  const handleJoin = (e) => {
    e.preventDefault()
    change(async () => {
      await joinHousehold(code)
      setCode('')
    }, "You're in. Your plants came along.")
  }

  const shared = household?.members.length > 1

  return (
    <section className="mb-8">
      <h2 className="text-sm font-semibold text-gray-400 dark:text-gray-500 uppercase tracking-wider mb-1">Household</h2>
      <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">
        Everyone in a household shares its plants. Your API keys and reminder time stay yours.
      </p>

      {household && (
        <div className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 divide-y divide-gray-100 dark:divide-gray-700">
          <div className="p-5">
            {household.is_owner ? (
              <>
                <label htmlFor="household-name" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Household name</label>
                <div className="flex gap-2">
                  <input id="household-name" type="text" maxLength={80} value={name} onChange={e => setName(e.target.value)} className={INPUT} />
                  <button
                    onClick={() => change(() => renameHousehold(name), 'Name saved.')}
                    disabled={busy || !name.trim() || name === household.name}
                    className={PRIMARY}
                  >
                    Save
                  </button>
                </div>
              </>
            ) : (
              <h3 className="font-semibold text-gray-900 dark:text-gray-100">{household.name}</h3>
            )}

            <ul className="mt-4 space-y-2">
              {household.members.map(member => (
                <li key={member.id} className="flex items-center justify-between gap-4 min-h-8">
                  <p className="text-sm text-gray-800 dark:text-gray-200 min-w-0 truncate">
                    {member.name}
                    <span className="text-gray-500 dark:text-gray-400">
                      {member.is_you && ' (you)'}{member.is_owner && shared && ' · owner'}
                    </span>
                  </p>
                  {household.is_owner && !member.is_you && (
                    <button onClick={() => handleRemove(member)} disabled={busy} aria-label={`Remove ${member.name}`} className={SECONDARY}>Remove</button>
                  )}
                </li>
              ))}
            </ul>
          </div>

          {household.is_owner && (
            <div className="p-5">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300">Invite someone</h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                    They enter the code when creating an account, or here in Settings if they already have one.
                  </p>
                </div>
                <button onClick={() => change(createInvite)} disabled={busy} className={PRIMARY}>Create code</button>
              </div>
              {household.invites.length > 0 && (
                <ul className="mt-4 space-y-3">
                  {household.invites.map(invite => (
                    <Invite key={invite.id} invite={invite} busy={busy} onCancel={i => change(() => cancelInvite(i.id))} />
                  ))}
                </ul>
              )}
            </div>
          )}

          {shared ? (
            <div className="p-5 flex items-center justify-between gap-4">
              <p className="text-xs text-gray-500 dark:text-gray-400">If you leave, the plants stay with the household.</p>
              <button onClick={handleLeave} disabled={busy} className={SECONDARY}>Leave household</button>
            </div>
          ) : (
            <form onSubmit={handleJoin} className="p-5">
              <label htmlFor="household-code" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Join another household</label>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">Your plants come with you.</p>
              <div className="flex gap-2">
                <input id="household-code" type="text" autoComplete="off" placeholder="Invite code" value={code} onChange={e => setCode(e.target.value)} className={INPUT} />
                <button type="submit" disabled={busy || !code.trim()} className={PRIMARY}>Join</button>
              </div>
            </form>
          )}
        </div>
      )}

      <div role="status">
        {notice && <p className="text-sm text-green-600 mt-2">✓ {notice}</p>}
      </div>
      {error && <p role="alert" className="text-sm text-red-500 mt-2">✗ {error}</p>}
    </section>
  )
}
