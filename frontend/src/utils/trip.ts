import type { components } from '../api/schema'

export type PlaceSuggestion = components['schemas']['PlaceSuggestion']
export type CheckpointInterval = components['schemas']['CheckpointInterval']
export type RoutePlanRequest = components['schemas']['RoutePlanRequest']

export const CHECKPOINT_INTERVALS = [10, 25, 50] as const satisfies readonly CheckpointInterval[]

/** The trip the driver submitted; App holds it and both screens read it. */
export interface Trip {
  driverName: string // trimmed; '' when not given; never sent to the API
  origin: PlaceSuggestion
  destination: PlaceSuggestion
  departureTime: string // ISO 8601 with the browser's UTC offset
  loadWeightLb: number
  intervalMiles: CheckpointInterval
}

/** The plan request for a trip. It leaves out the name, so the name never changes the query key. */
export function toPlanRequest(trip: Trip): RoutePlanRequest {
  return {
    origin: { lat: trip.origin.lat, lon: trip.origin.lon },
    destination: { lat: trip.destination.lat, lon: trip.destination.lon },
    departure_time: trip.departureTime,
    load_weight_lb: trip.loadWeightLb,
    checkpoint_interval_miles: trip.intervalMiles,
  }
}
