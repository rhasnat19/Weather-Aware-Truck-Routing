import type { components } from '../api/schema'
import { formatMiles } from './format'

type NearbyPlace = components['schemas']['NearbyPlace']

/** Closer than this, a checkpoint is simply "in" the town. */
export const NEAR_TOWN_MILES = 6

/** `Dallas, TX` from `Dallas, TX, United States`: drops the last part when there are three or more. */
export function shortPlaceLabel(label: string): string {
  const parts = label
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
  return parts.length >= 3 ? parts.slice(0, -1).join(', ') : label.trim()
}

/** `Joliet, IL` when the town is close, `9 mi from Joliet, IL` otherwise, `''` when unknown. */
export function nearbyPlaceLabel(place: NearbyPlace | null): string {
  if (place === null) return ''
  if (place.distance_miles < NEAR_TOWN_MILES) return place.name
  return `${formatMiles(place.distance_miles, { whole: true })} from ${place.name}`
}
