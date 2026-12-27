import { useState } from 'react'
import RoomInput from './RoomInput'

// Stays in view while you tap the plants that belong in a room.
export default function MovePlants({ count, rooms, onMove, onClose }) {
  const [room, setRoom] = useState('')
  const [moving, setMoving] = useState(false)
  const [failed, setFailed] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setMoving(true)
    setFailed(false)
    try {
      await onMove(room.trim())
      setRoom('')
    } catch {
      setFailed(true)
    }
    setMoving(false)
  }

  return (
    <form onSubmit={handleSubmit} aria-label="Set rooms"
      className="sticky bottom-24 md:bottom-4 z-10 mt-4 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl shadow-lg p-3">
      <p className="text-sm text-gray-600 dark:text-gray-300 mb-2">
        {count ? 'Which room are they in?' : 'Tap the plants that are in the same room.'}
      </p>
      {count > 0 && (
        <RoomInput rooms={rooms} value={room} onChange={setRoom} aria-label="Room" placeholder="e.g. Living room or Balcony" className="px-3 py-2" />
      )}
      {failed && <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">That didn't work. Check your connection and try again.</p>}
      <div className="flex gap-2 mt-2">
        {count > 0 && (
          <button type="submit" disabled={moving || !room.trim()} className="flex-1 bg-green-600 text-white py-2 rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50 transition-colors">
            {moving ? 'Moving…' : `Move ${count} ${count === 1 ? 'plant' : 'plants'}`}
          </button>
        )}
        <button type="button" onClick={onClose} className="flex-1 border border-gray-300 dark:border-gray-600 py-2 rounded-lg text-sm text-gray-700 dark:text-gray-300">Finish</button>
      </div>
    </form>
  )
}
