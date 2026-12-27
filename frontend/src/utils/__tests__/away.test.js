import { describe, it, expect } from 'vitest'
import { notListed, sitterList, sitterText, tripTitle } from '../away'

const plant = (id, name, over = {}) => ({ id, name, species: null, photo_url: null, location: null, how: null, ...over })
const answer = {
  plants: [
    plant(1, 'Basil', { how: 'Until it runs out at the bottom' }),
    plant(2, 'Fern', { location: 'Kitchen', species: 'Fern' }),
    plant(3, 'Ivy', { location: 'kitchen', species: 'Hedera helix' }),
    plant(4, 'Cactus', { location: 'Office' }),
    plant(5, 'New', {}),
  ],
  before: [4, 3],
  visits: [{ day: '2027-01-06', plant_ids: [1, 3] }, { day: '2027-01-13', plant_ids: [2, 3] }],
  no_schedule: [5],
}
const shape = (rooms) => rooms.map(({ room, items }) => [room, items.map(item => item.name)])

describe('sitterList', () => {
  it('sorts everything by room, and only explains the plants that need something', () => {
    const list = sitterList(answer)
    expect(shape(list.before)).toEqual([['Kitchen', ['Ivy']], ['Office', ['Cactus']]])
    expect(list.visits.map(({ day, rooms }) => [day, shape(rooms)])).toEqual([
      ['2027-01-06', [['Kitchen', ['Ivy']], ['Other plants', ['Basil']]]],
      ['2027-01-13', [['Kitchen', ['Fern', 'Ivy']]]],
    ])
    expect(shape(list.plants)).toEqual([['Kitchen', ['Fern', 'Ivy']], ['Other plants', ['Basil']]])
    expect(list.noSchedule.map(p => p.name)).toEqual(['New'])
  })

  it('is only sure about plants with a schedule', () => {
    expect(notListed(sitterList({ ...answer, no_schedule: [] }))).toBe("Plants that aren't on this list don't need any water.")
    expect(notListed(sitterList({ ...answer, no_schedule: [4, 5] }))).toContain('maybe Cactus, New: there is no plan for those')
  })

  it('has no rooms if you use none', () => {
    const list = sitterList({ ...answer, plants: answer.plants.map(p => ({ ...p, location: null })) })
    expect(shape(list.plants)).toEqual([[null, ['Basil', 'Fern', 'Ivy']]])
  })
})

it('writes it all down for a message', () => {
  const title = tripTitle('2026-12-30', '2027-01-17')
  expect(sitterText({ title, note: ' Key is with Sam \n', list: sitterList(answer) })).toBe(`Plant care, 30 December to 17 January 2027

Key is with Sam

Feel the soil first. If it is still wet, that plant can wait a few days.

WHEN TO WATER

Wednesday 6 January
Kitchen: Ivy
Other plants: Basil

Wednesday 13 January
Kitchen: Fern, Ivy

THE PLANTS

Kitchen
- Fern
- Ivy (Hedera helix)

Other plants
- Basil: Until it runs out at the bottom

Plants that aren't on this list don't need any water. Except maybe New: there is no plan for that one, so feel the soil now and then.`)
})
