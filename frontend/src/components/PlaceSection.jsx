import { useEffect, useState } from 'react'
import { formatDistanceToNow } from 'date-fns'
import { findPlaces, getPlace, removePlace, setPlace } from '../api/weather'
import { parseUtc } from '../utils/dates'
import WeatherCredit from './WeatherCredit'

// Where you live, for the weather. Only used for plants that live outside.
export default function PlaceSection() {
  const [current, setCurrent] = useState(null)  // null while loading
  const [query, setQuery] = useState('')
  const [found, setFound] = useState(null)      // null before searching
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const run = async (work) => {
    setBusy(true)
    setError(null)
    try {
      await work()
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'That failed. Try again in a moment.')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    getPlace().then(setCurrent).catch(() => setError("Couldn't load your location."))
  }, [])

  const search = (e) => {
    e.preventDefault()
    setFound(null)
    run(async () => setFound(await findPlaces(query.trim())))
  }

  const choose = (place) => run(async () => {
    setCurrent(await setPlace(place))
    setFound(null)
    setQuery('')
  })

  const remove = () => run(async () => setCurrent(await removePlace()))

  return (
    <div className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 p-5">
      <h3 className="font-semibold text-gray-900 dark:text-gray-100">Weather for outdoor plants</h3>
      <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
        Rain, heat and cold nights then count for plants that live outside. The weather service only gets what you search
        for here, and after that the location to within about 10 km. <WeatherCredit />
      </p>

      {current?.name && (
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
          <div className="flex-1 min-w-40">
            <p className="text-sm text-gray-900 dark:text-gray-100">📍 {current.name}</p>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              {current.updated_at
                ? `Updated ${formatDistanceToNow(parseUtc(current.updated_at), { addSuffix: true })}`
                : "Couldn't get the weather yet. It's tried again every hour."}
            </p>
          </div>
          <button onClick={remove} disabled={busy}
            className="shrink-0 text-sm border border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300 px-3 py-1.5 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-50 transition-colors">Remove location</button>
        </div>
      )}

      <form onSubmit={search} className="mt-3 flex gap-2">
        <input type="text" aria-label="Town or postcode" placeholder={current?.name ? 'Move to another town or postcode' : 'Town or postcode'}
          value={query} onChange={e => setQuery(e.target.value)}
          className="flex-1 min-w-0 border border-gray-300 dark:border-gray-600 rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100" />
        <button type="submit" disabled={busy || query.trim().length < 2}
          className="shrink-0 bg-green-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50 transition-colors">Search</button>
      </form>
      {found?.length === 0 && (
        <p className="mt-2 text-sm text-gray-600 dark:text-gray-300">Nothing found. Try a larger town nearby.</p>
      )}
      {found?.length > 0 && (
        <ul className="mt-2 border border-gray-200 dark:border-gray-700 rounded-lg divide-y divide-gray-100 dark:divide-gray-700">
          {found.map(place => (
            <li key={`${place.latitude},${place.longitude}`}>
              <button onClick={() => choose(place)} disabled={busy}
                className="w-full text-left px-4 py-2 text-sm text-gray-800 dark:text-gray-200 hover:bg-green-50 dark:hover:bg-green-900/20 disabled:opacity-50">{place.name}</button>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-red-500">✗ {error}</p>}
    </div>
  )
}
