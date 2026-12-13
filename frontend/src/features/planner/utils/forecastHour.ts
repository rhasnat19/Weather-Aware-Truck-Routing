import type { components } from '../../../api/schema'
import {
  formatDateTime,
  formatMile,
  formatRainInHr,
  formatSnowInHr,
  formatWindMph,
} from '../../../utils/format'
import { LAST_FORECAST_HOUR } from '../../../utils/forecastHours'
import { parseLocalInputValue } from '../../../utils/localInputValue'
import { nearbyPlaceLabel } from '../../../utils/placeLabels'
import { riskDisplay } from '../../../utils/riskDisplay'

type TruckHour = components['schemas']['TruckHour']

export const PLAY_STEP_MS = 450
export const HOUR_TICKS = [0, 12, 24, 36, 48] as const
// The map pill: true whether the hour is past the forecast horizon or its cells could not be fetched.
export const NO_FORECAST_THIS_HOUR = 'No forecast for this hour'

const HOUR_MS = 3_600_000

export function clampHour(hour: number): number {
  return Math.min(LAST_FORECAST_HOUR, Math.max(0, Math.round(hour)))
}

/** Epoch milliseconds `hour` hours after departure. */
export function hourInstant(departureTime: string, hour: number): number {
  return Date.parse(departureTime) + hour * HOUR_MS
}

/** `Departure`, `+12 h`: the slider's tick labels. */
export function tickLabel(hour: number): string {
  return hour === 0 ? 'Departure' : `+${hour} h`
}

/** `Departure` or `+7 h after departure`. */
export function hoursAfterDeparture(hour: number): string {
  return hour === 0 ? 'Departure' : `+${hour} h after departure`
}

/** What a screen reader hears for the slider's value: the absolute time first. */
export function hourValueText(departureTime: string, hour: number): string {
  const when = formatDateTime(hourInstant(departureTime, hour))
  if (hour === 0) return `${when}, departure`
  return `${when}, ${hour} ${hour === 1 ? 'hour' : 'hours'} after departure`
}

/** The slider hour nearest a `datetime-local` value, kept within 0–48; null while it is incomplete. */
export function hourFromDateTimeLocal(value: string, departureTime: string): number | null {
  const picked = parseLocalInputValue(value)
  if (picked === null) return null
  return clampHour((picked.getTime() - Date.parse(departureTime)) / HOUR_MS)
}

/** `Your truck on Route A · mile 312`, or `Route A · trip complete` once it has arrived. */
export function truckHeadline(at: TruckHour, routeId: string): string {
  return at.arrived
    ? `Route ${routeId} · trip complete`
    : `Your truck on Route ${routeId} · mile ${formatMile(at.mile)}`
}

/** `Tulsa, OK`, `14 mi from Rolla, MO`, `Arrived in …`, or `Mile 312` when no town is known. */
export function truckWhere(at: TruckHour, destinationLabel: string): string {
  if (at.arrived) return `Arrived in ${destinationLabel}`
  return nearbyPlaceLabel(at.place) || `Mile ${formatMile(at.mile)}`
}

/** Side-panel line: where the truck is, its level and conditions, or the API's reason if none. */
export function truckSummary(at: TruckHour, destinationLabel: string): string {
  const { weather } = at
  const place = nearbyPlaceLabel(at.place)
  const where = at.arrived
    ? `Arrived in ${destinationLabel}`
    : `Truck at mile ${formatMile(at.mile)}${place ? `, ${place}` : ''}`
  if (weather === null) return `${where} · ${at.reason}`
  const gusts = weather.gust_mph === null ? '' : ` (gusts ${formatWindMph(weather.gust_mph)})`
  return [
    where,
    riskDisplay(at.risk_level).label,
    `wind ${formatWindMph(weather.wind_mph)} mph${gusts}, rain ${formatRainInHr(weather.rain_in_hr)} in/hr, snow ${formatSnowInHr(weather.snow_in_hr)} in/hr`,
  ].join(' · ')
}
