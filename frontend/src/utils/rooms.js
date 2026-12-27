// A plant's room is whatever its location says, give or take capitals and spaces.
const tidy = (location) => (location || '').trim().replace(/\s+/g, ' ')

export const sameRoom = (a, b) => tidy(a).toLowerCase() === tidy(b).toLowerCase()

// [{ room, items }] sorted by name. The ones without a room come last, as room null.
export function byRoom(items, locationOf = (item) => item.location) {
  const groups = new Map()
  for (const item of items) {
    const room = tidy(locationOf(item))
    const key = room.toLowerCase()
    if (!groups.has(key)) groups.set(key, { room: room || null, items: [] })
    groups.get(key).items.push(item)
  }
  return [...groups.values()].sort((a, b) =>
    !a.room - !b.room || a.room.localeCompare(b.room, undefined, { numeric: true }))
}

// { plant id: room }, spelled the same for every plant in it
export const roomLookup = (plants) =>
  Object.fromEntries(byRoom(plants).flatMap(({ room, items }) => items.map(plant => [plant.id, room])))

export const roomNames = (plants) => byRoom(plants).map(group => group.room).filter(Boolean)
