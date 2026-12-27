// Worst first. "Unknown" comes before "safe", so that it is never overlooked.
const LEVELS = ['deadly', 'toxic', 'unknown', 'safe']

const BOTH = {
  deadly: 'Very toxic to cats and dogs',
  toxic: 'Toxic to cats and dogs',
  unknown: "We don't know if it is toxic to cats or dogs",
  safe: 'Not toxic to cats or dogs',
}

const ONE = { deadly: 'very toxic to', toxic: 'toxic to', unknown: 'not known for', safe: 'not toxic to' }

export function petSafety(pets) {
  const cats = pets?.cats || 'unknown'
  const dogs = pets?.dogs || 'unknown'
  const level = LEVELS.find((l) => l === cats || l === dogs)
  if (cats === dogs) return { level, text: BOTH[level] }
  const says = { cats: `${ONE[cats]} cats`, dogs: `${ONE[dogs]} dogs` }
  const text = level === cats ? `${says.cats}, ${says.dogs}` : `${says.dogs}, ${says.cats}`
  return { level, text: text[0].toUpperCase() + text.slice(1) }
}
