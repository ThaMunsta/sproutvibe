import { useState, useEffect } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { createPlant, searchSpecies, getSpecies, getWikiDescription, getAiCare } from '../api/plants'
import { createSchedule } from '../api/watering'
import { resolveMediaUrl } from '../api/client'
import OutdoorsSelect from '../components/OutdoorsSelect'

function useDebounce(value, delay) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return debounced
}

const TASK_ICONS = { water: '💧', fertilize: '🌱', mist: '💨', repot: '🪴' }

const SOURCE_CONFIG = {
  guide:       { label: 'House plant', cls: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' },
  perenual:    { label: 'Perenual',    cls: 'bg-blue-50 text-blue-500 dark:bg-blue-900/30 dark:text-blue-400' },
  floracodex:  { label: 'FloraCodex',  cls: 'bg-purple-50 text-purple-500 dark:bg-purple-900/30 dark:text-purple-400' },
  patio:       { label: 'Outdoor plant', cls: 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400' },
  inaturalist: { label: 'iNaturalist', cls: 'bg-teal-50 text-teal-600 dark:bg-teal-900/30 dark:text-teal-400' },
}

const CARE_SOURCES = {
  guide:    { label: 'From our plant guide', note: 'A starting point for an average home. Check the soil before watering.' },
  patio:    { label: 'From our plant guide', note: 'A starting point for a pot in usual summer weather. Check the soil before watering.' },
  perenual: { label: 'From Perenual', note: 'A rough guide from the Perenual plant database. Check the soil before watering.' },
  ai:       { label: 'AI suggestion', note: 'These are AI suggestions — always verify with a reliable plant care source.' },
}

const withLabel = ({ task_type, frequency_days, notes }) => ({
  task_type, frequency_days, notes, label: `every ${frequency_days} day${frequency_days !== 1 ? 's' : ''}`,
})

// What is known without asking an AI provider: our own advice for common house
// plants if there is any, or else what Perenual says about watering.
function knownCare(species) {
  if (species.care?.length) return { source: species.outdoors ? 'patio' : 'guide', tasks: species.care.map(withLabel) }
  if (species.watering_days) {
    return { source: 'perenual', tasks: [withLabel({ task_type: 'water', frequency_days: species.watering_days })] }
  }
  return { source: 'ai', tasks: [] }
}

export default function AddPlantPage() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', species: '', location: '', outdoors: null, notes: '', photo_url: null })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // Species search
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [loadingDetails, setLoadingDetails] = useState(false)
  const [selected, setSelected] = useState(null)      // full species detail
  const [apiUnavailable, setApiUnavailable] = useState(false)
  const [schedules, setSchedules] = useState([])       // suggested care tasks
  const [careSource, setCareSource] = useState(null)   // a key of CARE_SOURCES
  const [careError, setCareError] = useState(null)     // 'unconfigured' | 'failed'
  const debouncedQuery = useDebounce(query, 400)

  useEffect(() => {
    if (!debouncedQuery.trim() || apiUnavailable) { setResults([]); return }
    setSearching(true)
    searchSpecies(debouncedQuery)
      .then(setResults)
      .catch((err) => {
        if (err.response?.status === 503) setApiUnavailable(true)
        setResults([])
      })
      .finally(() => setSearching(false))
  }, [debouncedQuery])

  const handleSelect = async (preview) => {
    setResults([])
    setQuery('')
    setLoadingDetails(true)
    setCareError(null)
    try {
      // Try Perenual detail (has care data + description for paid plans)
      let species
      try {
        species = await getSpecies(preview.id, preview.source)
        species.thumbnail ||= preview.thumbnail
      } catch {
        // API failed (rate limit, key missing, etc.) — fall back to Wikipedia for description only
        const wiki = await getWikiDescription(preview.scientific_name).catch(() => ({}))
        species = { ...preview, description: wiki.description || null, thumbnail: wiki.thumbnail || preview.thumbnail }
      }
      setSelected(species)

      let { source, tasks } = knownCare(species)
      setCareSource(source)
      if (tasks.length === 0) {
        // Try AI care recommendations as fallback
        try {
          const ai = await getAiCare(species.common_name, species.scientific_name)
          tasks = ai.tasks.map(withLabel)
          // If AI also gave a summary and we have no description yet, use it
          if (!species.description && ai.care_summary) {
            species = { ...species, description: ai.care_summary }
          }
        } catch (err) {
          // Schedules stay empty and can be added by hand, but say why
          setCareError(err.response?.status === 503 ? 'unconfigured' : 'failed')
        }
      }
      setSchedules(tasks)

      setForm((f) => ({
        ...f,
        name: f.name || species.common_name,
        species: species.scientific_name || species.common_name,
        outdoors: species.outdoors ? 'open' : null,
        notes: f.notes || species.description || '',
        photo_url: f.photo_url || species.thumbnail || null,
      }))
    } catch {
      setSelected(preview)
      setForm((f) => ({
        ...f,
        name: f.name || preview.common_name,
        species: preview.scientific_name || preview.common_name,
        outdoors: preview.outdoors ? 'open' : null,
        photo_url: f.photo_url || preview.thumbnail || null,
      }))
    } finally {
      setLoadingDetails(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const plant = await createPlant(form)
      // Auto-create suggested care schedules
      await Promise.all(schedules.map(s => createSchedule(plant.id, {
        task_type: s.task_type,
        frequency_days: s.frequency_days,
        notes: s.notes,
      }).catch(() => null))) // don't block plant creation if a schedule fails
      navigate(`/plants/${plant.id}`)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create plant')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="p-4 md:p-8 max-w-2xl mx-auto">
      <div className="flex items-center gap-3 mb-6">
        <Link to="/" className="text-gray-400 hover:text-gray-600 text-lg">←</Link>
        <h1 className="text-xl font-bold text-gray-900 dark:text-gray-100">Add a plant</h1>
      </div>

      {/* Species search */}
      <div className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 p-5 mb-6">
        <h2 className="font-semibold text-gray-700 dark:text-gray-300 mb-1">Search plant database</h2>
        <p className="text-xs text-gray-400 dark:text-gray-500 mb-3">Find your plant to auto-fill details and care schedule</p>

        {apiUnavailable ? (
          <div className="text-sm text-amber-700 bg-amber-50 dark:bg-amber-900/20 rounded-lg p-3 flex items-center justify-between gap-3">
            <span>No plant database configured yet.</span>
            <Link to="/settings" className="font-medium text-amber-700 underline whitespace-nowrap">Go to Settings →</Link>
          </div>
        ) : (
          <div className="relative">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. Monstera, Snake plant, Tomato…"
              className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500"
            />
            {(searching || loadingDetails) && (
              <span className="absolute right-3 top-2.5 text-gray-400 text-sm">
                {loadingDetails ? 'Loading details…' : 'Searching…'}
              </span>
            )}
            {results.length > 0 && (
              <div className="absolute z-20 w-full mt-1 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl shadow-lg overflow-hidden">
                {results.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => handleSelect(r)}
                    className="w-full flex items-center gap-3 px-4 py-3 hover:bg-green-50 dark:hover:bg-green-900/20 text-left transition-colors"
                  >
                    {r.thumbnail ? (
                      <img src={r.thumbnail} className="w-10 h-10 rounded-lg object-cover shrink-0" />
                    ) : (
                      <div className="w-10 h-10 rounded-lg bg-green-100 dark:bg-green-900/30 flex items-center justify-center shrink-0 text-lg">🪴</div>
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <p className="font-medium text-gray-800 dark:text-gray-100 text-sm truncate">{r.common_name || r.scientific_name}</p>
                        {(() => { const src = SOURCE_CONFIG[r.source === 'guide' && r.outdoors ? 'patio' : r.source] || { label: r.source, cls: 'bg-gray-100 text-gray-500 dark:bg-gray-700 dark:text-gray-400' }; return (
                          <span className={`shrink-0 text-xs px-1.5 py-0.5 rounded font-medium ${src.cls}`}>{src.label}</span>
                        )})()}
                      </div>
                      <p className="text-xs text-gray-400 dark:text-gray-500 italic truncate">{r.scientific_name}</p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Selected species card */}
        {selected && (
          <div className="mt-4 bg-green-50 dark:bg-green-900/20 rounded-xl p-4">
            <div className="flex gap-4 mb-3">
              {selected.thumbnail && (
                <img src={selected.thumbnail} className="w-16 h-16 rounded-xl object-cover shrink-0" />
              )}
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-gray-800 dark:text-gray-100">{selected.common_name}</p>
                <p className="text-sm text-gray-500 dark:text-gray-400 italic">{selected.scientific_name}</p>
              </div>
              <button type="button" onClick={() => { setSelected(null); setSchedules([]); setCareError(null); setForm(f => ({ ...f, outdoors: null, photo_url: null })) }}
                className="text-gray-300 dark:text-gray-600 hover:text-gray-500 self-start text-lg leading-none">×</button>
            </div>

            {selected.description && (
              <p className="text-sm text-gray-600 dark:text-gray-300 mb-3 leading-relaxed">{selected.description}</p>
            )}

            {selected.light && (
              <p className="text-sm text-gray-600 dark:text-gray-300 mb-3">☀️ {selected.light}</p>
            )}

            {schedules.length > 0 && (
              <div>
                <div className="flex items-center gap-2 mb-2">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Care schedules to create automatically</p>
                  <span className="text-xs bg-purple-50 dark:bg-purple-900/20 text-purple-500 dark:text-purple-400 border border-purple-200 dark:border-purple-800 px-2 py-0.5 rounded-full">{CARE_SOURCES[careSource].label}</span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {schedules.map((s) => (
                    <span key={s.task_type} className="inline-flex items-center gap-1.5 bg-white dark:bg-gray-700 border border-green-200 dark:border-green-800 text-green-700 dark:text-green-400 text-xs px-3 py-1.5 rounded-full font-medium">
                      {TASK_ICONS[s.task_type]} {s.task_type} {s.label}
                    </span>
                  ))}
                </div>
                {schedules.some(s => s.notes) && (
                  <ul className="mt-2 space-y-1">
                    {schedules.filter(s => s.notes).map(s => (
                      <li key={s.task_type} className="text-xs text-gray-600 dark:text-gray-300">{TASK_ICONS[s.task_type]} {s.notes}</li>
                    ))}
                  </ul>
                )}
                <p className="text-xs text-gray-400 dark:text-gray-500 mt-2">
                  {CARE_SOURCES[careSource].note}
                </p>
              </div>
            )}

            {careError && (
              <p className="text-xs text-amber-700 dark:text-amber-400">
                {careError === 'unconfigured'
                  ? <>We don't have watering advice for this plant. You can add tasks yourself after saving it, or <Link to="/settings" className="font-medium underline">add an AI provider key in Settings</Link> to get suggestions.</>
                  : "Couldn't get care suggestions this time. You can still add tasks yourself after saving the plant."}
              </p>
            )}

            {schedules.length === 0 && !careError && !selected.description && (
              <p className="text-xs text-gray-400 dark:text-gray-500 italic">No extra care data available for this species on the free plan.</p>
            )}
          </div>
        )}
      </div>

      {/* Plant form */}
      <form onSubmit={handleSubmit} className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 p-5 space-y-4">
        <h2 className="font-semibold text-gray-700 dark:text-gray-300">Plant details</h2>

        {/* Photo preview from species database */}
        {form.photo_url && (
          <div className="flex items-center gap-3 p-3 bg-green-50 dark:bg-green-900/20 rounded-xl">
            <img src={resolveMediaUrl(form.photo_url)} className="w-14 h-14 rounded-lg object-cover shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="text-xs font-medium text-green-700 dark:text-green-400">Photo from plant database</p>
              <p className="text-xs text-gray-500 dark:text-gray-400">You can replace it after adding the plant</p>
            </div>
            <button type="button" onClick={() => setForm(f => ({ ...f, photo_url: null }))}
              className="text-gray-300 dark:text-gray-600 hover:text-gray-500 text-lg leading-none shrink-0">×</button>
          </div>
        )}

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Nickname *</label>
          <input
            type="text"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            required
            placeholder="e.g. My Monstera"
            className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Species</label>
          <input
            type="text"
            value={form.species}
            onChange={(e) => setForm({ ...form, species: e.target.value })}
            placeholder="e.g. Monstera deliciosa"
            className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500"
          />
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Location</label>
          <input
            type="text"
            value={form.location}
            onChange={(e) => setForm({ ...form, location: e.target.value })}
            placeholder="e.g. Living room window"
            className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500"
          />
        </div>
        <div>
          <label htmlFor="plant-outdoors" className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Indoors or outdoors</label>
          <OutdoorsSelect id="plant-outdoors" value={form.outdoors} onChange={(outdoors) => setForm({ ...form, outdoors })} className="px-4 py-2.5" />
          {form.outdoors && <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">Its watering follows the weather once you set your location in Settings.</p>}
        </div>
        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Description / notes</label>
          <textarea
            value={form.notes}
            onChange={(e) => setForm({ ...form, notes: e.target.value })}
            rows={4}
            placeholder="Fetched automatically when you pick a species, or write your own…"
            className="w-full border border-gray-300 dark:border-gray-600 rounded-lg px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-green-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500"
          />
        </div>

        {error && <p className="text-red-500 text-sm">{error}</p>}
        <button
          type="submit"
          disabled={loading}
          className="w-full bg-green-600 text-white py-3 rounded-xl font-medium hover:bg-green-700 disabled:opacity-50 transition-colors"
        >
          {loading
            ? 'Adding…'
            : schedules.length > 0
              ? `Add plant + ${schedules.length} care task${schedules.length > 1 ? 's' : ''}`
              : 'Add plant'}
        </button>
      </form>
    </div>
  )
}
