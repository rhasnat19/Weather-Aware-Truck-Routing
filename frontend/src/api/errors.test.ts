import { describe, expect, it } from 'vitest'
import { ApiError, describeError, parseErrorEnvelope } from './errors'

describe('ApiError', () => {
  it('parses the { code, message, fields } envelope', () => {
    const error = new ApiError(400, {
      code: 'validation_error',
      message: 'Some fields need attention.',
      fields: { 'origin.lat': ['Ensure this value is less than or equal to 90.'] },
    })
    expect(error).toBeInstanceOf(Error)
    expect(error.status).toBe(400)
    expect(error.code).toBe('validation_error')
    expect(error.message).toBe('Some fields need attention.')
    expect(error.fields).toEqual({
      'origin.lat': ['Ensure this value is less than or equal to 90.'],
    })
    expect(error.hasEnvelope).toBe(true)
  })

  it('treats missing or malformed fields as no field errors', () => {
    expect(new ApiError(503, { code: 'provider_unavailable', message: 'Retry.' }).fields).toEqual(
      {},
    )
    const odd = new ApiError(400, {
      code: 'validation_error',
      message: 'Bad.',
      fields: { load_weight_lb: 'not a list', departure_time: [1, 'Too far ahead.'] },
    })
    expect(odd.fields).toEqual({ departure_time: ['Too far ahead.'] })
  })

  it('survives a body that is not the envelope, such as a proxy HTML page or nothing', () => {
    const html = new ApiError(502, '<html><body>Bad gateway</body></html>')
    expect(html.code).toBe('unknown')
    expect(html.hasEnvelope).toBe(false)
    expect(html.message).toBe('Request failed with status 502')
    expect(new ApiError(429, undefined).code).toBe('throttled')
  })

  it('keeps Retry-After in seconds and ignores HTTP-date values', () => {
    expect(new ApiError(429, undefined, '30').retryAfterSeconds).toBe(30)
    expect(new ApiError(429, undefined, 'Wed, 21 Oct 2026 07:28:00 GMT').retryAfterSeconds).toBe(
      null,
    )
    expect(new ApiError(429, undefined).retryAfterSeconds).toBe(null)
  })

  it('rejects envelopes without a string code and message', () => {
    expect(parseErrorEnvelope({ code: 400, message: 'x' })).toBeNull()
    expect(parseErrorEnvelope(['validation_error'])).toBeNull()
  })
})

describe('describeError', () => {
  it('labels validation messages with the form field they belong to', () => {
    const message = describeError(
      new ApiError(400, {
        code: 'validation_error',
        message: 'Some fields need attention.',
        fields: {
          'origin.lat': ['Out of range.'],
          departure_time: ['Too far ahead.'],
          non_field_errors: ['The places are less than 1 mile apart.'],
        },
      }),
    )
    expect(message.kind).toBe('validation')
    expect(message.fieldMessages).toEqual([
      { label: 'From', message: 'Out of range.' },
      { label: 'Departure', message: 'Too far ahead.' },
      { label: null, message: 'The places are less than 1 mile apart.' },
    ])
  })

  it.each([
    ['no_route_found', 400, 'no_route'],
    ['trip_too_long', 400, 'trip_too_long'],
    ['throttled', 429, 'throttled'],
    ['provider_unavailable', 503, 'provider'],
    ['provider_bad_response', 502, 'provider'],
    ['server_error', 500, 'server'],
  ])('turns %s into a %s-kind message', (code, status, kind) => {
    const message = describeError(new ApiError(status, { code, message: 'x', fields: {} }))
    expect(message.kind).toBe(kind)
    expect(message.title).not.toBe('')
  })

  it('explains a router timeout in its own words', () => {
    const message = describeError(
      new ApiError(504, { code: 'routing_timeout', message: 'x', fields: {} }),
    )
    expect(message).toEqual({
      kind: 'routing_timeout',
      title: 'The routes took too long to work out',
      detail:
        'Finding three truck routes for this trip takes longer than the planner waits. A shorter trip, or a start or end point a little way off, may work.',
      fieldMessages: [],
    })
  })

  it('keeps a 504 that is not the API’s envelope, such as a proxy’s page, a generic server error', () => {
    const message = describeError(new ApiError(504, '<html><body>Gateway Timeout</body></html>'))
    expect(message.kind).toBe('server')
    expect(message.title).not.toBe('The routes took too long to work out')
  })

  it('says when to try again after a throttle', () => {
    const message = describeError(
      new ApiError(429, { code: 'throttled', message: 'x', fields: {} }, '20'),
    )
    expect(message.detail).toContain('about 20 seconds')
  })

  const BUSY = 'The planner is busy.'
  const DAILY = 'The daily request limit has been reached.'

  it.each([
    [null, BUSY, 'Wait a moment, then try again.'],
    ['1', BUSY, 'Try again in a second.'],
    ['89', BUSY, 'Try again in about 89 seconds.'],
    ['90', BUSY, 'Try again in about 2 minutes.'],
    [String(3599), BUSY, 'Try again in about 60 minutes.'],
    [String(3600), DAILY, 'Try again in about 60 minutes.'],
    [String(89 * 60), DAILY, 'Try again in about 89 minutes.'],
    [String(90 * 60), DAILY, 'Try again in about 2 hours.'],
    [String(6 * 3600), DAILY, 'Try again in about 6 hours.'],
    [String(23 * 3600 + 59 * 60), DAILY, 'Try again in about 24 hours.'],
    [String(24 * 3600), DAILY, 'Try again in about 24 hours.'],
  ])('words a Retry-After of %s as "%s %s"', (retryAfter, lead, hint) => {
    const message = describeError(
      new ApiError(429, { code: 'throttled', message: 'x', fields: {} }, retryAfter),
    )
    expect(message.detail).toBe(`${lead} ${hint}`)
  })

  it('treats a rejected fetch as a network failure', () => {
    expect(describeError(new TypeError('Failed to fetch')).kind).toBe('network')
  })

  it('treats a 5xx without an envelope as a server that is not ready', () => {
    expect(describeError(new ApiError(503, '<html />')).kind).toBe('server')
  })
})
