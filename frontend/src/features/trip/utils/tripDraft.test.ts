import { describe, expect, it } from 'vitest'
import { toLocalInputValue } from '../../../utils/localInputValue'
import {
  formErrorsFromApi,
  initialDraft,
  OVER_GROSS_LIMIT_MESSAGE,
  parseLoad,
  toTrip,
  validateDraft,
  validateField,
  type TripDraft,
} from './tripDraft'

const now = new Date(2026, 11, 13, 9, 7)
const dallas = { label: 'Dallas, TX, United States', lat: 32.77663, lon: -96.79699 }
const chicago = { label: 'Chicago, IL, United States', lat: 41.87811, lon: -87.6298 }

function draft(patch: Partial<TripDraft> = {}): TripDraft {
  return {
    driverName: '',
    origin: dallas,
    destination: chicago,
    departure: '2026-12-14T06:00',
    load: '42000',
    interval: 25,
    ...patch,
  }
}

describe('trip draft', () => {
  it('starts empty, departing at the next quarter hour and checking every 25 mi', () => {
    expect(initialDraft(null, now)).toEqual({
      driverName: '',
      origin: null,
      destination: null,
      departure: '2026-12-13T09:15',
      load: '',
      interval: 25,
    })
  })

  it('accepts whole pounds from 1 to 80,000, with or without commas', () => {
    expect(parseLoad('1')).toBe(1)
    expect(parseLoad('42,000')).toBe(42000)
    expect(parseLoad(' 80000 ')).toBe(80_000)
    expect(parseLoad('80,000')).toBe(80_000)
    expect(parseLoad('0')).toBeNull()
    expect(parseLoad('80001')).toBeNull()
    expect(parseLoad('42000.5')).toBeNull()
    expect(parseLoad('-5')).toBeNull()
  })

  it('uses the API’s wording for a load over the federal gross limit', () => {
    expect(OVER_GROSS_LIMIT_MESSAGE).toBe(
      'Over the 80,000 lb federal gross limit. Heavier loads need a state oversize permit, which this app does not plan.',
    )
  })

  it.each([
    ['', 'Enter the load weight in pounds.'],
    ['   ', 'Enter the load weight in pounds.'],
    ['80001', OVER_GROSS_LIMIT_MESSAGE],
    ['250,000', OVER_GROSS_LIMIT_MESSAGE],
    ['1000000', OVER_GROSS_LIMIT_MESSAGE],
    ['abc', 'Enter a whole number of pounds from 1 to 80,000.'],
    ['0', 'Enter a whole number of pounds from 1 to 80,000.'],
    ['42000.5', 'Enter a whole number of pounds from 1 to 80,000.'],
    ['-5', 'Enter a whole number of pounds from 1 to 80,000.'],
    ['1', undefined],
    ['80,000', undefined],
  ])('checks a load of %j', (load, message) => {
    expect(validateField('load', draft({ load }), now)).toBe(message)
  })

  it('requires picked places that differ', () => {
    expect(validateField('origin', draft({ origin: null }), now)).toMatch(/starting place/)
    expect(validateField('destination', draft({ destination: null }), now)).toMatch(/destination/)
    expect(validateField('destination', draft({ destination: dallas }), now)).toMatch(/different/)
  })

  it('bounds the departure to 15 minutes in the past and 14 days ahead', () => {
    const at = (date: Date) =>
      validateField('departure', draft({ departure: toLocalInputValue(date) }), now)
    expect(at(new Date(2026, 11, 13, 8, 52))).toBeUndefined()
    expect(at(new Date(2026, 11, 13, 8, 51))).toMatch(/15 minutes/)
    expect(at(new Date(2026, 11, 27, 9, 7))).toBeUndefined()
    expect(at(new Date(2026, 11, 27, 9, 8))).toMatch(/14 days/)
    expect(validateField('departure', draft({ departure: '' }), now)).toMatch(/Enter/)
  })

  it('finds no errors in a complete trip and builds it with an offset and a trimmed name', () => {
    const complete = draft({ driverName: '  Jordan Rivera ', load: '42,000' })
    expect(validateDraft(complete, now)).toEqual({})
    const trip = toTrip(complete)
    expect(trip).toMatchObject({
      driverName: 'Jordan Rivera',
      loadWeightLb: 42000,
      intervalMiles: 25,
    })
    expect(trip?.departureTime).toMatch(/[+-]\d{2}:\d{2}$/)
  })

  it('places the API field errors beside the matching fields', () => {
    expect(
      formErrorsFromApi({
        'origin.lat': ['Out of range.'],
        departure_time: ['Too far ahead.', 'Must have an offset.'],
        non_field_errors: ['The places are less than 1 mile apart.'],
      }),
    ).toEqual({
      origin: 'Out of range.',
      departure: 'Too far ahead. Must have an offset.',
      form: 'The places are less than 1 mile apart.',
    })
  })
})
