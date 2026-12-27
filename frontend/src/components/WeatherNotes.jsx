import { Link } from 'react-router-dom'
import { degrees } from '../utils/weather'
import WeatherCredit from './WeatherCredit'

const CARD = 'rounded-xl border px-4 py-3 text-sm'

// Only speaks up when the plants outside need something because of the weather.
export default function WeatherNotes({ weather }) {
  if (!weather) return null
  const { is_hot: isHot, high, low_tonight: low, too_cold_for: plants } = weather
  if (!isHot && !plants.length) return null
  return (
    <div className="mb-6 space-y-2">
      {plants.length > 0 && (
        <div className={`${CARD} bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800 text-blue-900 dark:text-blue-200`}>
          <p className="font-medium">🥶 Cold night coming, {degrees(low)}</p>
          <p className="mt-0.5">
            Bring in or cover:{' '}
            {plants.map((plant, i) => (
              <span key={plant.id}>{i > 0 && ', '}<Link to={`/plants/${plant.id}`} className="underline">{plant.name}</Link></span>
            ))}
          </p>
        </div>
      )}
      {isHot && (
        <div className={`${CARD} bg-orange-50 dark:bg-orange-900/20 border-orange-200 dark:border-orange-800 text-orange-900 dark:text-orange-200`}>
          <p className="font-medium">☀️ Hot today, {degrees(high)}</p>
          <p className="mt-0.5">Check the pots outside again this evening. Small ones can dry out in a day.</p>
        </div>
      )}
      <p className="text-xs text-gray-500 dark:text-gray-400"><WeatherCredit /></p>
    </div>
  )
}
