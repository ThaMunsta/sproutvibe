import { format, parseISO } from 'date-fns'
import { byRoom, roomLookup } from './rooms'

export const weekday = (day) => format(parseISO(day), 'EEEE d MMMM')

export const tripTitle = (leave, back) =>
  `Plant care, ${format(parseISO(leave), 'd MMMM')} to ${format(parseISO(back), 'd MMMM yyyy')}`

export const CHECK_SOIL = 'Feel the soil first. If it is still wet, that plant can wait a few days.'

export const notListed = ({ noSchedule }) => {
  const rest = "Plants that aren't on this list don't need any water."
  if (!noSchedule.length) return rest
  const names = noSchedule.map(plant => plant.name).join(', ')
  return `${rest} Except maybe ${names}: there is no plan for ${noSchedule.length > 1 ? 'those' : 'that one'}, so feel the soil now and then.`
}

// The answer of the server with plants for ids, by room: what to water before
// you leave, on each visit, and everything a sitter has to know about.
export function sitterList({ plants, before, visits, no_schedule }) {
  const byId = Object.fromEntries(plants.map(plant => [plant.id, plant]))
  const rooms = roomLookup(plants)
  const unknownRoom = Object.values(rooms).some(Boolean) ? 'Other plants' : null
  const grouped = (ids) => byRoom(ids.map(id => byId[id]), plant => rooms[plant.id])
    .map(({ room, items }) => ({ room: room || unknownRoom, items }))
  const needed = new Set(visits.flatMap(visit => visit.plant_ids))
  return {
    before: grouped(before),
    visits: visits.map(({ day, plant_ids }) => ({ day, rooms: grouped(plant_ids) })),
    plants: grouped(plants.map(plant => plant.id).filter(id => needed.has(id))),
    noSchedule: no_schedule.map(id => byId[id]),
  }
}

// The same list for in a message.
export function sitterText({ title, note, list }) {
  const inRoom = ({ room, items }) => `${room ? `${room}: ` : ''}${items.map(plant => plant.name).join(', ')}`
  return [
    title,
    note.trim(),
    CHECK_SOIL,
    'WHEN TO WATER',
    ...list.visits.map(({ day, rooms }) => [weekday(day), ...rooms.map(inRoom)].join('\n')),
    'THE PLANTS',
    ...list.plants.map(({ room, items }) => [
      ...(room ? [room] : []),
      ...items.map(({ name, species, how }) =>
        `- ${name}${species && species !== name ? ` (${species})` : ''}${how ? `: ${how}` : ''}`),
    ].join('\n')),
    notListed(list),
  ].filter(Boolean).join('\n\n')
}
