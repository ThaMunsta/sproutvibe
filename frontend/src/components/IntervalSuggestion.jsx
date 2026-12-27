// Shown after watering a plant whose soil was still wet when it came due.
export default function IntervalSuggestion({ plantName, from, to, inWinter, onAccept, onDismiss, className = '' }) {
  return (
    <div role="status" className={`rounded-xl border border-green-200 dark:border-green-800 bg-green-50 dark:bg-green-900/20 p-3 ${className}`}>
      <p className="text-xs text-gray-700 dark:text-gray-300">
        {plantName ? `${plantName}'s soil` : 'The soil'} took about {to} days to dry. Water every {to} days instead of {from}{inWinter ? ' in winter' : ''}?
      </p>
      <div className="flex gap-2 mt-2">
        <button onClick={onAccept} className="bg-green-600 text-white text-xs px-3 py-1.5 rounded-lg font-medium hover:bg-green-700 transition-colors">
          Change to {to} days
        </button>
        <button onClick={onDismiss} className="text-gray-500 dark:text-gray-400 text-xs px-2">
          Keep {from}
        </button>
      </div>
    </div>
  )
}
