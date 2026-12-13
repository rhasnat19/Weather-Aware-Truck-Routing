import { describe, expect, it } from 'vitest'
import { parseLocalInputValue, toLocalInputValue } from './localInputValue'

describe('datetime-local values', () => {
  it('writes local time from a date or an epoch', () => {
    const local = new Date(2026, 11, 14, 6, 5)
    expect(toLocalInputValue(local)).toBe('2026-12-14T06:05')
    expect(toLocalInputValue(local.getTime())).toBe('2026-12-14T06:05')
  })

  it('reads a datetime-local value as local time', () => {
    expect(parseLocalInputValue('2026-12-14T06:00')?.getTime()).toBe(
      new Date(2026, 11, 14, 6, 0).getTime(),
    )
    expect(parseLocalInputValue('2026-12-14T06:00:30')?.getSeconds()).toBe(30)
  })

  it('refuses an empty or incomplete value', () => {
    expect(parseLocalInputValue('')).toBeNull()
    expect(parseLocalInputValue('2026-12-14')).toBeNull()
    expect(parseLocalInputValue('not a date')).toBeNull()
  })
})
