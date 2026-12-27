import { describe, it, expect } from 'vitest'
import { byRoom, roomNames } from '../rooms'

const at = (...locations) => locations.map((location, i) => ({ id: i + 1, location }))
const shape = (groups) => groups.map(({ room, items }) => [room, items.map(item => item.id)])

describe('byRoom', () => {
  it('sorts by name, with the plants without a room last', () => {
    expect(shape(byRoom(at(null, 'Kitchen', 'Bedroom 10', '', 'Bedroom 2', '  '))))
      .toEqual([['Bedroom 2', [5]], ['Bedroom 10', [3]], ['Kitchen', [2]], [null, [1, 4, 6]]])
  })

  it('ignores capitals and extra spaces', () => {
    expect(shape(byRoom(at('Living room', ' living  Room ')))).toEqual([['Living room', [1, 2]]])
  })

  it('keeps different places apart', () => {
    expect(byRoom(at('Bedroom', 'Bedroom 2'))).toHaveLength(2)
  })

  it('can look the room up elsewhere', () => {
    expect(shape(byRoom([{ id: 7 }], () => 'Office'))).toEqual([['Office', [7]]])
  })
})

it('names only real rooms', () => {
  expect(roomNames(at(null, 'Office', 'office', 'Den'))).toEqual(['Den', 'Office'])
  expect(roomNames([])).toEqual([])
})
