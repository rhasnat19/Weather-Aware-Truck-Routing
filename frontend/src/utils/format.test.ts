import { describe, expect, it } from 'vitest'
import {
  formatAverageRisk,
  formatDateTime,
  formatDay,
  formatDuration,
  formatLoad,
  formatMile,
  formatMiles,
  formatRainInHr,
  formatSnowInHr,
  formatTime,
  formatTimeZoneName,
  formatWeekday,
  formatWeekdayTime,
  formatWindMph,
} from './format'

const CHICAGO = 'America/Chicago'
const departure = '2026-12-14T12:00:00Z'

describe('format', () => {
  it('formats miles with at most one decimal, or whole miles on request', () => {
    expect(formatMiles(1234.56)).toBe('1,234.6 mi')
    expect(formatMiles(12.5)).toBe('12.5 mi')
    expect(formatMiles(25)).toBe('25 mi')
    expect(formatMiles(0)).toBe('0 mi')
    expect(formatMiles(967.6, { whole: true })).toBe('968 mi')
  })

  it('formats loads with thousands separators', () => {
    expect(formatLoad(42000)).toBe('42,000')
    expect(formatLoad(1_000_000)).toBe('1,000,000')
  })

  it('formats durations as minutes under an hour, else hours and padded minutes', () => {
    expect(formatDuration(35 * 60)).toBe('35 min')
    expect(formatDuration(780)).toBe('13 min')
    expect(formatDuration(0)).toBe('0 min')
    expect(formatDuration(9 * 3600 + 5 * 60)).toBe('9 h 05 m')
    expect(formatDuration(15960)).toBe('4 h 26 m')
    expect(formatDuration(59 * 60 + 40)).toBe('1 h 00 m')
  })

  it('formats weather values with their fixed precision', () => {
    expect(formatWindMph(27.6)).toBe('28')
    expect(formatRainInHr(0.123)).toBe('0.12')
    expect(formatRainInHr(0)).toBe('0.00')
    expect(formatSnowInHr(1.25)).toBe('1.3')
    expect(formatSnowInHr(0)).toBe('0.0')
    expect(formatAverageRisk(0.5)).toBe('0.50')
  })

  it('formats date-times in the given time zone', () => {
    expect(formatDateTime(departure, CHICAGO)).toBe('Mon, Dec 14, 6:00 AM')
    expect(formatWeekdayTime(departure, CHICAGO)).toBe('Mon 6:00 AM')
    expect(formatTime(departure, CHICAGO)).toBe('6:00 AM')
    expect(formatDay(departure, CHICAGO)).toBe('Mon, Dec 14')
    expect(formatWeekday(departure, CHICAGO)).toBe('Mon')
  })

  it('shows the same instant in another zone with that zone’s wall clock', () => {
    expect(formatDateTime(departure, 'UTC')).toBe('Mon, Dec 14, 12:00 PM')
  })

  it('prints a mile marker whole, with thousands separators and no unit', () => {
    expect(formatMile(60.899)).toBe('61')
    expect(formatMile(1250.4)).toBe('1,250')
    expect(formatMile(0)).toBe('0')
    expect(formatMile(-0.2)).toBe('0')
  })

  it('names the zone the way the clock reads it on that date', () => {
    expect(formatTimeZoneName(departure, CHICAGO)).toBe('CST')
    expect(formatTimeZoneName('2026-07-01T12:00:00Z', CHICAGO)).toBe('CDT')
    expect(formatTimeZoneName(departure, 'UTC')).toBe('UTC')
    expect(formatTimeZoneName(departure, 'Asia/Kolkata')).toBe('GMT+5:30')
  })

  it('uses plain spaces, so display fonts never miss a narrow no-break space', () => {
    expect(formatTime(departure, CHICAGO)).not.toMatch(/[\u202f\u00a0]/)
  })
})
