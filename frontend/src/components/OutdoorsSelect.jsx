import { OUTDOORS } from '../utils/weather'

// The value is null for a plant that lives indoors.
export default function OutdoorsSelect({ value, onChange, className = '', ...props }) {
  return (
    <select {...props} value={value || ''} onChange={e => onChange(e.target.value || null)}
      className={`w-full border border-gray-300 dark:border-gray-600 rounded-lg text-sm bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 ${className}`}>
      {Object.entries(OUTDOORS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select>
  )
}
