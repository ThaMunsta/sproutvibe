import { resolveMediaUrl } from '../api/client'
import { CHECK_SOIL, notListed, weekday } from '../utils/away'

const HEADING = 'font-semibold text-gray-800 dark:text-gray-100 break-after-avoid'

// The page for the plant sitter, on the screen as well as on paper.
export default function SitterSheet({ title, note, list }) {
  return (
    <article className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-gray-100 dark:border-gray-700 p-5 space-y-5 text-sm text-gray-700 dark:text-gray-300 print:border-0 print:shadow-none print:p-0">
      <header className="space-y-2">
        <h2 className="text-xl font-bold text-gray-900 dark:text-gray-100">{title}</h2>
        {note.trim() && <p className="whitespace-pre-line text-gray-900 dark:text-gray-100">{note.trim()}</p>}
        <p>{CHECK_SOIL}</p>
      </header>

      <section className="space-y-3">
        <h3 className={HEADING}>When to water</h3>
        {list.visits.map(({ day, rooms }) => (
          <section key={day} className="break-inside-avoid border-t border-gray-100 dark:border-gray-700 pt-2">
            <h4 className="font-medium text-gray-900 dark:text-gray-100">{weekday(day)}</h4>
            {rooms.map(({ room, items }) => (
              <div key={room} className="flex flex-wrap gap-x-4 gap-y-1 mt-1">
                {room && <span className="text-gray-500 dark:text-gray-400">{room}</span>}
                {items.map(plant => (
                  <span key={plant.id} className="inline-flex items-center gap-1.5">
                    <span aria-hidden="true" className="w-3.5 h-3.5 rounded-sm border border-gray-400 shrink-0" />
                    {plant.name}
                  </span>
                ))}
              </div>
            ))}
          </section>
        ))}
      </section>

      <section className="space-y-3">
        <h3 className={HEADING}>The plants</h3>
        {list.plants.map(({ room, items }) => (
          <section key={room} className="space-y-3">
            {room && <h4 className="text-gray-500 dark:text-gray-400 font-medium break-after-avoid">{room}</h4>}
            {items.map(plant => (
              <div key={plant.id} className="flex gap-3 break-inside-avoid">
                {plant.photo_url
                  ? <img src={resolveMediaUrl(plant.photo_url)} alt="" className="w-16 h-16 rounded-lg object-cover shrink-0" />
                  : <div aria-hidden="true" className="w-16 h-16 rounded-lg bg-green-50 dark:bg-green-900/30 flex items-center justify-center text-3xl shrink-0">🪴</div>}
                <div className="min-w-0">
                  <p className="font-medium text-gray-900 dark:text-gray-100">
                    {plant.name}
                    {plant.species && plant.species !== plant.name && <span className="font-normal italic text-gray-500 dark:text-gray-400"> {plant.species}</span>}
                  </p>
                  {plant.how && <p>{plant.how}</p>}
                </div>
              </div>
            ))}
          </section>
        ))}
      </section>

      <p className="border-t border-gray-100 dark:border-gray-700 pt-3">{notListed(list)}</p>
    </article>
  )
}
