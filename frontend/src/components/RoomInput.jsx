import { useEffect, useState } from 'react'
import { getPlants } from '../api/plants'
import { roomNames, sameRoom } from '../utils/rooms'

// Type a new room, or tap one that is already in use. Looks those up itself
// unless the page knows them.
export default function RoomInput({ rooms, value, onChange, className = '', ...props }) {
  const [found, setFound] = useState([])

  useEffect(() => {
    // Without them you can still type
    if (!rooms) getPlants().then(plants => setFound(roomNames(plants))).catch(() => {})
  }, [rooms])

  const choices = rooms || found
  return (
    <div>
      <input {...props} type="text" value={value} onChange={e => onChange(e.target.value)}
        className={`w-full border border-gray-300 dark:border-gray-600 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500 ${className}`} />
      {choices.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mt-2 max-h-24 overflow-y-auto">
          {choices.map(room => (
            <button key={room} type="button" onClick={() => onChange(room)} aria-pressed={sameRoom(room, value)}
              className={`text-xs px-2.5 py-1.5 rounded-full border transition-colors ${sameRoom(room, value)
                ? 'bg-green-600 border-green-600 text-white'
                : 'border-gray-300 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:border-green-400'}`}>
              {room}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
