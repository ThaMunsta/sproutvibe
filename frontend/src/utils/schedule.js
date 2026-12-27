const PAUSED = 0

// Days between two times in winter, 0 if it is paused then. Null if
// winter mode is off, or if the weather takes care of it.
const winterDays = (s) =>
  s.auto_winter_days == null || (s.follows_weather && s.winter_days == null) ? null : (s.winter_days ?? s.auto_winter_days)

export function intervalText(schedule) {
  const { frequency_days: days } = schedule
  const winter = winterDays(schedule)
  const text = `Every ${days} day${days !== 1 ? 's' : ''}${schedule.follows_weather ? ', adjusted to the weather' : ''}`
  if (winter === null || winter === days) return text
  return winter === PAUSED ? `${text}, not in winter` : `${text}, ${winter} in winter`
}

// What the edit form shows, and back to what the server wants.
export const winterChoice = ({ winter_days: days }) =>
  days == null ? { winter: 'auto', winterDays: '' }
    : days === PAUSED ? { winter: 'paused', winterDays: '' }
      : { winter: 'days', winterDays: days }

export const fromWinterChoice = ({ winter, winterDays: days }) =>
  winter === 'auto' ? null : winter === 'paused' ? PAUSED : Number(days)

export const automaticText = ({ auto_winter_days: days, follows_weather: byWeather }) =>
  byWeather ? 'automatic (by the weather)'
    : days === PAUSED ? 'automatic (paused)' : `automatic (every ${days} day${days !== 1 ? 's' : ''})`

// After "done": the soil took longer to dry than the interval that applies now.
export const suggestionFrom = (updated) => updated.suggested_frequency_days
  ? { from: updated.current_days, to: updated.suggested_frequency_days, inWinter: updated.in_winter }
  : null

export const acceptSuggestion = ({ to, inWinter }) => inWinter ? { winter_days: to } : { frequency_days: to }
