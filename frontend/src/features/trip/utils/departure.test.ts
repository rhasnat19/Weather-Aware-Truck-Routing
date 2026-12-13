import { describe, expect, it } from 'vitest'
import { toLocalInputValue } from '../../../utils/localInputValue'
import { nextQuarterHour, toOffsetIso } from './departure'

const OFFSET_ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$/

describe('departure helpers', () => {
  it('rounds up to the next quarter hour', () => {
    expect(toLocalInputValue(nextQuarterHour(new Date(2026, 11, 14, 6, 7, 30)))).toBe(
      '2026-12-14T06:15',
    )
    expect(toLocalInputValue(nextQuarterHour(new Date(2026, 11, 14, 6, 0, 0)))).toBe(
      '2026-12-14T06:15',
    )
    expect(toLocalInputValue(nextQuarterHour(new Date(2026, 11, 14, 23, 50)))).toBe(
      '2026-12-15T00:00',
    )
  })

  it('writes ISO 8601 with an explicit offset for the same instant', () => {
    const local = new Date(2026, 11, 14, 6, 0)
    const iso = toOffsetIso(local)
    expect(iso).toMatch(OFFSET_ISO)
    expect(iso.startsWith('2026-12-14T06:00:00')).toBe(true)
    expect(new Date(iso).getTime()).toBe(local.getTime())
  })

  it('uses the offset of that date, so a summer date keeps its own offset', () => {
    const summer = new Date(2026, 6, 1, 12, 0)
    expect(new Date(toOffsetIso(summer)).getTime()).toBe(summer.getTime())
  })
})
