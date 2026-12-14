import type { ApiFieldErrors } from '../../../api/errors'
import { assertNever } from '../../../utils/assertNever'
import type { CheckpointInterval, PlaceSuggestion, Trip } from '../../../utils/trip'
import { parseLocalInputValue, toLocalInputValue } from '../../../utils/localInputValue'
import { nextQuarterHour, toOffsetIso } from './departure'

/** What the form holds while the driver edits it. */
export interface TripDraft {
  driverName: string
  origin: PlaceSuggestion | null
  destination: PlaceSuggestion | null
  departure: string // datetime-local value, local time
  load: string
  interval: CheckpointInterval
}

export const TRIP_FIELDS = ['origin', 'destination', 'departure', 'load', 'interval'] as const
export type TripField = (typeof TRIP_FIELDS)[number]
export type FormErrors = Partial<Record<TripField | 'form', string>>

// These mirror the API's bounds; the API stays the authority.
export const MAX_LOAD_LB = 80_000
export const OVER_GROSS_LIMIT_MESSAGE =
  'Over the 80,000 lb federal gross limit. Heavier loads need a state oversize permit, which this app does not plan.'
const PAST_GRACE_MS = 15 * 60_000
const MAX_AHEAD_MS = 14 * 24 * 60 * 60_000

export function initialDraft(trip: Trip | null, now: Date): TripDraft {
  if (trip) {
    return {
      driverName: trip.driverName,
      origin: trip.origin,
      destination: trip.destination,
      departure: toLocalInputValue(new Date(trip.departureTime)),
      load: String(trip.loadWeightLb),
      interval: trip.intervalMiles,
    }
  }
  return {
    driverName: '',
    origin: null,
    destination: null,
    departure: toLocalInputValue(nextQuarterHour(now)),
    load: '',
    interval: 25,
  }
}

/** Bounds for the departure picker, as datetime-local values. */
export function departureBounds(now: Date): { min: string; max: string } {
  return {
    min: toLocalInputValue(new Date(now.getTime() - PAST_GRACE_MS)),
    max: toLocalInputValue(new Date(now.getTime() + MAX_AHEAD_MS)),
  }
}

/** Any whole number of pounds (commas allowed), before the range check, else null. */
function wholePounds(value: string): number | null {
  const digits = value.replace(/[,\s]/g, '')
  return /^\d+$/.test(digits) ? Number(digits) : null
}

/** A whole number of pounds from 1 to 80,000 (commas allowed), else null. */
export function parseLoad(value: string): number | null {
  const pounds = wholePounds(value)
  return pounds !== null && pounds >= 1 && pounds <= MAX_LOAD_LB ? pounds : null
}

export function samePlace(a: PlaceSuggestion, b: PlaceSuggestion): boolean {
  return a.label === b.label && a.lat === b.lat && a.lon === b.lon
}

function sameLocation(a: PlaceSuggestion, b: PlaceSuggestion): boolean {
  return a.label === b.label || (a.lat === b.lat && a.lon === b.lon)
}

export function validateField(field: TripField, draft: TripDraft, now: Date): string | undefined {
  switch (field) {
    case 'origin':
      return draft.origin ? undefined : 'Pick your starting place from the list.'
    case 'destination':
      if (!draft.destination) return 'Pick your destination from the list.'
      if (draft.origin && sameLocation(draft.origin, draft.destination)) {
        return 'Pick a destination different from your start.'
      }
      return undefined
    case 'departure': {
      const departure = parseLocalInputValue(draft.departure)
      if (!departure) return 'Enter a departure date and time.'
      if (departure.getTime() < now.getTime() - PAST_GRACE_MS) {
        return 'Departure can be at most 15 minutes in the past.'
      }
      if (departure.getTime() > now.getTime() + MAX_AHEAD_MS) {
        return 'Departure must be within the next 14 days.'
      }
      return undefined
    }
    case 'load': {
      if (draft.load.trim() === '') return 'Enter the load weight in pounds.'
      const pounds = wholePounds(draft.load)
      if (pounds !== null && pounds > MAX_LOAD_LB) return OVER_GROSS_LIMIT_MESSAGE
      return parseLoad(draft.load) === null
        ? 'Enter a whole number of pounds from 1 to 80,000.'
        : undefined
    }
    case 'interval':
      return undefined
    default:
      return assertNever(field)
  }
}

export function validateDraft(draft: TripDraft, now: Date): FormErrors {
  const errors: FormErrors = {}
  for (const field of TRIP_FIELDS) {
    const message = validateField(field, draft, now)
    if (message) errors[field] = message
  }
  return errors
}

/** The trip to submit, or null if the draft is not valid yet. */
export function toTrip(draft: TripDraft): Trip | null {
  const departure = parseLocalInputValue(draft.departure)
  const load = parseLoad(draft.load)
  if (!draft.origin || !draft.destination || !departure || load === null) return null
  return {
    driverName: draft.driverName.trim(),
    origin: draft.origin,
    destination: draft.destination,
    departureTime: toOffsetIso(departure),
    loadWeightLb: load,
    intervalMiles: draft.interval,
  }
}

const API_FIELD_TO_FORM: Record<string, TripField> = {
  origin: 'origin',
  destination: 'destination',
  departure_time: 'departure',
  load_weight_lb: 'load',
  checkpoint_interval_miles: 'interval',
}

/** The API's 400 field errors, placed beside the matching form fields; anything else goes above the button. */
export function formErrorsFromApi(fields: ApiFieldErrors): FormErrors {
  const errors: FormErrors = {}
  for (const [path, messages] of Object.entries(fields)) {
    const key = API_FIELD_TO_FORM[path.split('.')[0] ?? path] ?? 'form'
    const text = messages.join(' ')
    errors[key] = errors[key] ? `${errors[key]} ${text}` : text
  }
  return errors
}
