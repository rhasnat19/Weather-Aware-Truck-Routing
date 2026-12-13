import type { components } from './schema'

export type ErrorEnvelope = components['schemas']['Error']
export type ApiFieldErrors = ErrorEnvelope['fields']

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function parseFields(value: unknown): ApiFieldErrors {
  if (!isRecord(value)) return {}
  const fields: ApiFieldErrors = {}
  for (const [path, messages] of Object.entries(value)) {
    if (!Array.isArray(messages)) continue
    const strings = messages.filter((message): message is string => typeof message === 'string')
    if (strings.length > 0) fields[path] = strings
  }
  return fields
}

/** The `{ code, message, fields }` envelope, or null when the body is something else (a proxy's HTML page, nothing). */
export function parseErrorEnvelope(body: unknown): ErrorEnvelope | null {
  if (!isRecord(body) || typeof body.code !== 'string' || typeof body.message !== 'string') {
    return null
  }
  return { code: body.code, message: body.message, fields: parseFields(body.fields) }
}

function parseRetryAfter(header: string | null | undefined): number | null {
  if (!header || !/^\d+$/.test(header.trim())) return null
  return Number(header.trim())
}

/** A non-2xx answer from the API. A rejected fetch (network failure) is never an ApiError. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: ApiFieldErrors
  readonly retryAfterSeconds: number | null
  readonly hasEnvelope: boolean

  constructor(status: number, body: unknown, retryAfter?: string | null) {
    const envelope = parseErrorEnvelope(body)
    super(envelope?.message ?? `Request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.hasEnvelope = envelope !== null
    this.code = envelope?.code ?? (status === 429 ? 'throttled' : 'unknown')
    this.fields = envelope?.fields ?? {}
    this.retryAfterSeconds = parseRetryAfter(retryAfter)
  }
}

export type ErrorKind =
  | 'validation'
  | 'no_route'
  | 'trip_too_long'
  | 'routing_timeout'
  | 'throttled'
  | 'provider'
  | 'server'
  | 'network'
  | 'unknown'

export interface FieldMessage {
  label: string | null
  message: string
}

/** What the driver reads for an error, and which kind of action fits it. */
export interface DriverMessage {
  kind: ErrorKind
  title: string
  detail: string
  fieldMessages: FieldMessage[]
}

const FIELD_LABELS: Record<string, string> = {
  origin: 'From',
  destination: 'To',
  departure_time: 'Departure',
  load_weight_lb: 'Load weight',
  checkpoint_interval_miles: 'Weather check interval',
  q: 'Place search',
}

function fieldMessages(fields: ApiFieldErrors): FieldMessage[] {
  return Object.entries(fields).flatMap(([path, messages]) => {
    const root = path.split('.')[0] ?? path
    const label = root === 'non_field_errors' ? null : (FIELD_LABELS[root] ?? root)
    return messages.map((message) => ({ label, message }))
  })
}

const MINUTE = 60
const HOUR = 60 * MINUTE

// Seconds under 90 s, minutes under 90 min, then whole hours (a daily limit reads "about 24 hours").
function waitHint(seconds: number | null): string {
  if (seconds === null) return 'Wait a moment, then try again.'
  if (seconds <= 1) return 'Try again in a second.'
  if (seconds < 90) return `Try again in about ${seconds} seconds.`
  if (seconds < 90 * MINUTE) return `Try again in about ${Math.round(seconds / MINUTE)} minutes.`
  return `Try again in about ${Math.round(seconds / HOUR)} hours.`
}

// The per-minute limit never asks for more than a minute; an hour or more means the daily limit.
function throttleLead(seconds: number | null): string {
  return seconds !== null && seconds >= HOUR
    ? 'The daily request limit has been reached.'
    : 'The planner is busy.'
}

export function describeError(error: unknown): DriverMessage {
  const plain = (kind: ErrorKind, title: string, detail: string): DriverMessage => ({
    kind,
    title,
    detail,
    fieldMessages: [],
  })

  if (!(error instanceof ApiError)) {
    return plain(
      'network',
      "Can't reach the planner",
      'Check your connection, then try again. If the server was asleep, it can take up to a minute to wake up.',
    )
  }

  switch (error.code) {
    case 'validation_error':
      return {
        kind: 'validation',
        title: 'Some trip details need fixing',
        detail: 'The planner could not accept this trip.',
        fieldMessages: fieldMessages(error.fields),
      }
    case 'no_route_found':
      return plain(
        'no_route',
        'No truck route found',
        'There is no truck route between these two places. Check the start and the destination.',
      )
    case 'trip_too_long':
      return plain(
        'trip_too_long',
        'Too many weather checks for this trip',
        'This trip is too long to check that often. Check the weather less often, then plan again.',
      )
    case 'routing_timeout':
      return plain(
        'routing_timeout',
        'The routes took too long to work out',
        'Finding three truck routes for this trip takes longer than the planner waits. A shorter trip, or a start or end point a little way off, may work.',
      )
    case 'throttled':
      return plain(
        'throttled',
        'Too many requests',
        `${throttleLead(error.retryAfterSeconds)} ${waitHint(error.retryAfterSeconds)}`,
      )
    case 'provider_unavailable':
      return plain(
        'provider',
        'Route or weather service unavailable',
        'A route or weather provider is not answering. Try again in a minute.',
      )
    case 'provider_bad_response':
      return plain(
        'provider',
        'A data provider sent a bad answer',
        'A route or weather provider answered with something we could not read. Try again in a minute.',
      )
    case 'server_error':
      return plain('server', 'Something went wrong on our side', 'Try again in a minute.')
    default:
      if (error.status >= 500) {
        return plain(
          'server',
          'The server is not ready',
          'It may be waking up. Try again in a minute.',
        )
      }
      return plain(
        'unknown',
        'Something went wrong',
        error.hasEnvelope ? error.message : 'Try again.',
      )
  }
}
