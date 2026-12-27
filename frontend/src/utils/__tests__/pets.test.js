import { describe, it, expect } from 'vitest'
import { petSafety } from '../pets'

describe('petSafety', () => {
  it.each([
    ['toxic', 'toxic', 'toxic', 'Toxic to cats and dogs'],
    ['deadly', 'deadly', 'deadly', 'Very toxic to cats and dogs'],
    ['safe', 'safe', 'safe', 'Not toxic to cats or dogs'],
    // The worst one comes first
    ['deadly', 'toxic', 'deadly', 'Very toxic to cats, toxic to dogs'],
    ['safe', 'toxic', 'toxic', 'Toxic to dogs, not toxic to cats'],
    ['toxic', null, 'toxic', 'Toxic to cats, not known for dogs'],
    // Half an answer is not good news
    ['safe', null, 'unknown', 'Not known for dogs, not toxic to cats'],
  ])('cats %s, dogs %s', (cats, dogs, level, text) => {
    expect(petSafety({ cats, dogs })).toEqual({ level, text })
  })

  it('never calls a plant safe that it does not know', () => {
    const unknown = { level: 'unknown', text: "We don't know if it is toxic to cats or dogs" }
    expect(petSafety(null)).toEqual(unknown)
    expect(petSafety(undefined)).toEqual(unknown)
    expect(petSafety({ cats: null, dogs: null })).toEqual(unknown)
  })
})
