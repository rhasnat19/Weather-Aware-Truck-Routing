import { describe, expect, it } from 'vitest'
import type { components } from '../../../api/schema'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { formatDateTime } from '../../../utils/format'
import { toLocalInputValue } from '../../../utils/localInputValue'
import {
  clampHour,
  hourFromDateTimeLocal,
  hourInstant,
  hourValueText,
  hoursAfterDeparture,
  tickLabel,
  truckHeadline,
  truckSummary,
  truckWhere,
} from './forecastHour'

type TruckHour = components['schemas']['TruckHour']

const departure = '2026-12-14T12:00:00Z'

function hourAt(index: number): TruckHour {
  const at = planRecommended.routes[0]?.hourly[index]
  if (!at) throw new Error(`The fixture has no hour ${index}`)
  return at
}

describe('forecast hour helpers', () => {
  it('keeps hours whole and within 0–48', () => {
    expect(clampHour(-3)).toBe(0)
    expect(clampHour(6.6)).toBe(7)
    expect(clampHour(60)).toBe(48)
  })

  it('labels the ticks and the offset from departure', () => {
    expect(tickLabel(0)).toBe('Departure')
    expect(tickLabel(24)).toBe('+24 h')
    expect(hoursAfterDeparture(0)).toBe('Departure')
    expect(hoursAfterDeparture(7)).toBe('+7 h after departure')
  })

  it('gives the slider an absolute time to announce', () => {
    const sevenHours = formatDateTime(hourInstant(departure, 7))
    expect(hourValueText(departure, 0)).toBe(`${formatDateTime(departure)}, departure`)
    expect(hourValueText(departure, 1)).toContain('1 hour after departure')
    expect(hourValueText(departure, 7)).toBe(`${sevenHours}, 7 hours after departure`)
  })

  it('round-trips an hour through the datetime-local field in the browser’s zone', () => {
    const value = toLocalInputValue(hourInstant(departure, 9))
    expect(value).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/)
    expect(hourFromDateTimeLocal(value, departure)).toBe(9)
  })

  it('ignores an incomplete time and clamps one outside the 48 hours', () => {
    expect(hourFromDateTimeLocal('', departure)).toBeNull()
    expect(hourFromDateTimeLocal('not a date', departure)).toBeNull()
    expect(hourFromDateTimeLocal(toLocalInputValue(hourInstant(departure, 70)), departure)).toBe(48)
  })
})

describe('where the truck is', () => {
  it('names the route and mile while driving, and says the trip is complete on arrival', () => {
    const driving: TruckHour = { ...hourAt(1), arrived: false, mile: 61.4 }
    expect(truckHeadline(driving, 'A')).toBe('Your truck on Route A · mile 61')
    expect(truckHeadline({ ...driving, arrived: true }, 'A')).toBe('Route A · trip complete')
    expect(truckHeadline({ ...driving, mile: 1250.4 }, 'B')).toBe(
      'Your truck on Route B · mile 1,250',
    )
  })

  it('uses the town, the distance to it, or the mile when no town is known', () => {
    const base = hourAt(1)
    expect(truckWhere({ ...base, place: { name: 'Tulsa, OK', distance_miles: 2 } }, 'X')).toBe(
      'Tulsa, OK',
    )
    expect(truckWhere({ ...base, place: { name: 'Rolla, MO', distance_miles: 14.4 } }, 'X')).toBe(
      '14 mi from Rolla, MO',
    )
    expect(truckWhere({ ...base, place: null, mile: 312.2 }, 'X')).toBe('Mile 312')
    expect(truckWhere({ ...base, arrived: true }, 'Chicago, IL')).toBe('Arrived in Chicago, IL')
  })

  it('sums the hour up in one line', () => {
    expect(truckSummary(hourAt(0), 'X')).toContain('wind')
  })

  it.each(['Forecast unavailable', 'No forecast published for this hour'])(
    'keeps where the truck is and gives the API’s reason "%s" when the hour has no forecast',
    (reason) => {
      const at = { ...hourAt(0), weather: null, risk_level: null, reason, arrived: false }
      expect(truckSummary({ ...at, place: null, mile: 312.2 }, 'X')).toBe(
        `Truck at mile 312 · ${reason}`,
      )
      expect(
        truckSummary({ ...at, place: { name: 'Rolla, MO', distance_miles: 14.4 }, mile: 98 }, 'X'),
      ).toBe(`Truck at mile 98, 14 mi from Rolla, MO · ${reason}`)
      expect(truckSummary({ ...at, arrived: true }, 'Chicago, IL')).toBe(
        `Arrived in Chicago, IL · ${reason}`,
      )
    },
  )
})
