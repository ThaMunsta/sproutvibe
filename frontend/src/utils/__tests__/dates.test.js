import { describe, it, expect } from 'vitest'
import { parseUtc } from '../dates'

describe('parseUtc', () => {
  it('reads a bare timestamp as UTC', () => {
    expect(parseUtc('2026-12-24T12:00:00.123456').toISOString()).toBe('2026-12-24T12:00:00.123Z')
  })

  it('keeps an explicit timezone', () => {
    expect(parseUtc('2026-12-24T12:00:00Z').toISOString()).toBe('2026-12-24T12:00:00.000Z')
    expect(parseUtc('2026-12-24T12:00:00-05:00').toISOString()).toBe('2026-12-24T17:00:00.000Z')
  })
})
