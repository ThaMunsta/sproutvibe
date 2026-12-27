import { petSafety } from '../utils/pets'

const COLOURS = {
  deadly: 'text-red-700 dark:text-red-400 font-semibold',
  toxic: 'text-orange-700 dark:text-orange-400 font-medium',
  safe: 'text-green-700 dark:text-green-400',
  unknown: 'text-gray-500 dark:text-gray-400',
}

const ADVICE = {
  deadly: 'Keep it well away from your pets. If one ate any of it, call a vet right away, even if it seems fine.',
  toxic: 'Keep it out of reach of your pets, and call your vet if one ate some of it.',
  safe: 'Chewing on any plant can still upset a stomach.',
}

export default function PetSafety({ pets, className = '' }) {
  const { level, text } = petSafety(pets)
  return (
    <div className={`text-sm ${className}`}>
      <p className={COLOURS[level]}>🐾 {text}</p>
      {pets && (
        <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
          {ADVICE[level]}{' '}
          <a href={pets.source_url} target="_blank" rel="noreferrer" className="underline">Source: {pets.source}</a>
        </p>
      )}
    </div>
  )
}
