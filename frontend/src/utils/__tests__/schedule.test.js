import { describe, it, expect } from 'vitest'
import { acceptSuggestion, automaticText, fromWinterChoice, intervalText, suggestionFrom, winterChoice } from '../schedule'

const water = { frequency_days: 7, winter_days: null, auto_winter_days: 9 }

describe('intervalText', () => {
  it.each([
    ['Every 7 days, 9 in winter', water],
    ['Every 7 days, 12 in winter', { ...water, winter_days: 12 }],
    ['Every 7 days, not in winter', { ...water, winter_days: 0 }],
    ['Every 30 days, not in winter', { frequency_days: 30, winter_days: null, auto_winter_days: 0 }],
    ['Every 7 days', { ...water, winter_days: 7 }],
    // Winter mode is off, whatever was picked for the task before
    ['Every 7 days', { ...water, winter_days: 0, auto_winter_days: null }],
    // Outside the weather takes care of winter too, unless somebody chose
    ['Every 7 days, adjusted to the weather', { ...water, follows_weather: true }],
    ['Every 7 days, adjusted to the weather, not in winter', { ...water, follows_weather: true, winter_days: 0 }],
    ['Every 1 day', { frequency_days: 1, winter_days: null, auto_winter_days: 1 }],
  ])('%s', (text, schedule) => expect(intervalText(schedule)).toBe(text))
})

describe('the choice for winter', () => {
  it.each([null, 0, 12])('is the same after a round trip: %s', (days) => {
    expect(fromWinterChoice(winterChoice({ winter_days: days }))).toBe(days)
  })
  it('says what automatic comes down to', () => {
    expect(automaticText(water)).toBe('automatic (every 9 days)')
    expect(automaticText({ auto_winter_days: 0 })).toBe('automatic (paused)')
    expect(automaticText({ ...water, follows_weather: true })).toBe('automatic (by the weather)')
  })
})

it('puts a suggestion in the season it is about', () => {
  const done = { suggested_frequency_days: 12, current_days: 9, in_winter: true }
  expect(suggestionFrom({ ...done, suggested_frequency_days: null })).toBeNull()
  expect(acceptSuggestion(suggestionFrom(done))).toEqual({ winter_days: 12 })
  expect(acceptSuggestion(suggestionFrom({ ...done, in_winter: false }))).toEqual({ frequency_days: 12 })
})
