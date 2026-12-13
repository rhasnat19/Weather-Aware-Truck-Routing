import { describe, expect, it } from 'vitest'
import { NEAR_TOWN_MILES, nearbyPlaceLabel, shortPlaceLabel } from './placeLabels'

describe('shortPlaceLabel', () => {
  it('drops the country from a three-part label', () => {
    expect(shortPlaceLabel('Dallas, TX, United States')).toBe('Dallas, TX')
  })

  it('drops only the last part of a longer label', () => {
    expect(shortPlaceLabel('Springfield, Sangamon County, IL, United States')).toBe(
      'Springfield, Sangamon County, IL',
    )
  })

  it('keeps a label of one or two parts as it is', () => {
    expect(shortPlaceLabel('Chicago, IL')).toBe('Chicago, IL')
    expect(shortPlaceLabel('Chicago')).toBe('Chicago')
  })
})

describe('nearbyPlaceLabel', () => {
  it('gives the bare town name when the town is close', () => {
    expect(nearbyPlaceLabel({ name: 'Rolla, MO', distance_miles: NEAR_TOWN_MILES - 0.1 })).toBe(
      'Rolla, MO',
    )
  })

  it('gives the distance to the town otherwise, in whole miles', () => {
    expect(nearbyPlaceLabel({ name: 'Rolla, MO', distance_miles: NEAR_TOWN_MILES })).toBe(
      '6 mi from Rolla, MO',
    )
    expect(nearbyPlaceLabel({ name: 'Rolla, MO', distance_miles: 13.6 })).toBe(
      '14 mi from Rolla, MO',
    )
  })

  it('gives nothing when the place is unknown', () => {
    expect(nearbyPlaceLabel(null)).toBe('')
  })
})
