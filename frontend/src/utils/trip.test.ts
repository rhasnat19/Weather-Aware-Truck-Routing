import { describe, expect, it } from 'vitest'
import { toPlanRequest, type Trip } from './trip'

const trip: Trip = {
  driverName: 'Jordan Rivera',
  origin: { label: 'Dallas, TX, United States', lat: 32.77663, lon: -96.79699 },
  destination: { label: 'Chicago, IL, United States', lat: 41.87811, lon: -87.6298 },
  departureTime: '2026-12-14T06:00:00-06:00',
  loadWeightLb: 42000,
  intervalMiles: 25,
}

describe('toPlanRequest', () => {
  it('sends coordinates, departure, load and interval, and never the name', () => {
    const request = toPlanRequest(trip)
    expect(request).toEqual({
      origin: { lat: 32.77663, lon: -96.79699 },
      destination: { lat: 41.87811, lon: -87.6298 },
      departure_time: '2026-12-14T06:00:00-06:00',
      load_weight_lb: 42000,
      checkpoint_interval_miles: 25,
    })
    expect(JSON.stringify(request)).not.toContain('Jordan')
  })

  it('gives the same request whatever the name, so the name never changes the query key', () => {
    expect(toPlanRequest({ ...trip, driverName: '' })).toEqual(toPlanRequest(trip))
  })
})
