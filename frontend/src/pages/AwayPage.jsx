import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { format } from 'date-fns'
import { getAwayPlan } from '../api/away'
import { isNativeApp } from '../api/diagnostics'
import SitterSheet from '../components/SitterSheet'
import { sitterList, sitterText, tripTitle, weekday } from '../utils/away'

const FIELD = 'w-full border border-gray-300 dark:border-gray-600 rounded-lg px-3 py-2 text-sm bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 dark:scheme-dark'
const CARD = 'bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-gray-100 dark:border-gray-700 p-5'
const NOTE = 'away-note'

// Printing a page is up to the browser, which the Android app doesn't have.
const canPrint = !isNativeApp()

export default function AwayPage() {
  const [params, setParams] = useSearchParams()
  const leave = params.get('leave') || ''
  const back = params.get('back') || ''
  const today = format(new Date(), 'yyyy-MM-dd')
  const problem = leave && leave < today ? 'The day you leave has already passed.'
    : leave && back && back <= leave ? "The day you're back has to be after the day you leave."
      : null
  const trip = leave && back && !problem ? `${leave} ${back}` : null

  const [result, setResult] = useState(null) // { trip, plan } or { trip, error }
  const [retries, setRetries] = useState(0)
  // Kept while you look something up on another page
  const [note, setNote] = useState(() => sessionStorage.getItem(NOTE) || '')
  const [sent, setSent] = useState(null) // 'copied' | 'failed'

  useEffect(() => {
    if (!trip) return
    let current = true
    getAwayPlan(leave, back)
      .then(plan => current && setResult({ trip, plan }), error => current && setResult({ trip, error }))
    return () => { current = false }
  }, [trip, leave, back, retries])

  const title = trip && tripTitle(leave, back)
  useEffect(() => {
    if (!title) return
    const before = document.title
    document.title = title // what a PDF of it will be called
    return () => { document.title = before }
  }, [title])

  const retry = () => {
    setResult(null)
    setRetries(n => n + 1)
  }

  const setDate = (name) => (e) => {
    setParams(prev => {
      const next = new URLSearchParams(prev)
      next.set(name, e.target.value)
      return next
    }, { replace: true })
  }

  const changeNote = (e) => {
    setNote(e.target.value)
    setSent(null)
    sessionStorage.setItem(NOTE, e.target.value)
  }

  const shown = trip && result?.trip === trip ? result : null
  const list = shown?.plan && sitterList(shown.plan)

  const handleShare = async () => {
    const text = sitterText({ title, note, list })
    setSent(null)
    try {
      if (navigator.share) {
        await navigator.share({ title, text })
      } else {
        await navigator.clipboard.writeText(text)
        setSent('copied')
      }
    } catch (err) {
      // Closing the share menu again is not a failure
      if (err.name !== 'AbortError') setSent('failed')
    }
  }

  return (
    <div className="p-4 md:p-8 max-w-2xl mx-auto space-y-5 print:p-0 print:max-w-none">
      <div className="flex items-center gap-3 print:hidden">
        <Link to="/" aria-label="Back" className="text-gray-400 hover:text-gray-600 text-xl">←</Link>
        <h1 className="text-2xl font-bold text-gray-800 dark:text-gray-100">Going away</h1>
      </div>

      <div className={`${CARD} print:hidden`}>
        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300 min-w-0">
            <span className="block mb-1">Day you leave</span>
            <input type="date" value={leave} min={today} onChange={setDate('leave')} className={FIELD} />
          </label>
          <label className="text-sm font-medium text-gray-700 dark:text-gray-300 min-w-0">
            <span className="block mb-1">Day you're back</span>
            <input type="date" value={back} min={leave || today} onChange={setDate('back')} className={FIELD} />
          </label>
        </div>
        {!trip && (
          <p className={`mt-3 text-sm ${problem ? 'text-red-600 dark:text-red-400' : 'text-gray-500 dark:text-gray-400'}`}>
            {problem || 'Pick your dates to see what to water before you go, and get a list for whoever looks after your plants.'}
          </p>
        )}
      </div>

      {trip && !shown && <p className="text-gray-400 text-center py-8">Loading…</p>}
      {shown?.error && (
        <div role="alert" className="text-center py-8 text-sm text-gray-600 dark:text-gray-300">
          <p>{shown.error.response?.data?.detail || "Couldn't make a plan. Check your connection and try again."}</p>
          <button onClick={retry} className="mt-2 text-green-600 font-medium hover:text-green-700">Try again</button>
        </div>
      )}

      {list && (
        <>
          <section className={`${CARD} space-y-3 text-sm text-gray-700 dark:text-gray-300 print:hidden`}>
            <h2 className="font-semibold text-gray-800 dark:text-gray-100">Before you leave</h2>
            {list.before.length > 0 ? (
              <>
                <p>Water these on {weekday(leave)}:</p>
                <ul className="space-y-1">
                  {list.before.map(({ room, items }) => (
                    <li key={room}>
                      {room && <span className="text-gray-500 dark:text-gray-400">{room}: </span>}
                      {items.map(plant => plant.name).join(', ')}
                    </li>
                  ))}
                </ul>
              </>
            ) : <p>Nothing needs water on the day you leave.</p>}
            <p className="text-gray-500 dark:text-gray-400">
              This counts on you doing what is due until then. Feeding, misting and repotting can wait until you're back.
            </p>
            {list.noSchedule.length > 0 && (
              <p className="text-amber-700 dark:text-amber-400">
                ⚠️ Not in this plan, because they have no watering schedule:{' '}
                {list.noSchedule.map((plant, i) => (
                  <span key={plant.id}>{i > 0 && ', '}<Link to={`/plants/${plant.id}`} className="underline">{plant.name}</Link></span>
                ))}
              </p>
            )}
          </section>

          {list.visits.length === 0 ? (
            <p className={`${CARD} text-sm text-green-700 dark:text-green-400`}>
              ✅ {list.noSchedule.length > 0 ? 'The other plants need' : 'Your plants need'} no water until you're back, so you don't need a sitter for them.
            </p>
          ) : (
            <>
              <div className={`${CARD} print:hidden`}>
                <label className="text-sm font-medium text-gray-700 dark:text-gray-300">
                  <span className="block mb-1">Note for your plant sitter</span>
                  <textarea value={note} onChange={changeNote} rows={3} className={FIELD}
                    placeholder="e.g. The watering can is under the sink. Call me if something looks sad." />
                </label>
                <div className="flex gap-2 mt-3">
                  {canPrint && (
                    <button onClick={() => window.print()} className="flex-1 bg-green-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-green-700 transition-colors">
                      Print or save as PDF
                    </button>
                  )}
                  {(navigator.share || navigator.clipboard) && (
                    <button onClick={handleShare} className="flex-1 border border-gray-300 dark:border-gray-600 py-2 rounded-lg text-sm font-medium text-gray-700 dark:text-gray-300 hover:border-green-400 transition-colors">
                      {navigator.share ? 'Send as a message' : sent === 'copied' ? 'Copied' : 'Copy as text'}
                    </button>
                  )}
                </div>
                {sent === 'failed' && <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">Couldn't send it. Try printing or copying it instead.</p>}
              </div>
              <SitterSheet title={title} note={note} list={list} />
            </>
          )}
        </>
      )}
    </div>
  )
}
