import { describe, expect, it } from 'vitest'
import { ApiError } from '../api/errors'
import { MAX_RETRIES, queryDefaults, shouldRetry } from './queryClient'

describe('shouldRetry', () => {
  it('retries at most once, so a failure costs two requests and not three', () => {
    expect(MAX_RETRIES).toBe(1)
    expect(queryDefaults.retry).toBe(shouldRetry)
  })

  it('never retries a 4xx', () => {
    expect(shouldRetry(0, new ApiError(400, undefined))).toBe(false)
    expect(shouldRetry(0, new ApiError(429, undefined))).toBe(false)
  })

  it('retries a 5xx once', () => {
    const error = new ApiError(503, undefined)
    expect(shouldRetry(0, error)).toBe(true)
    expect(shouldRetry(1, error)).toBe(false)
  })

  it('never retries a router timeout, which fails the same way again', () => {
    expect(
      shouldRetry(0, new ApiError(504, { code: 'routing_timeout', message: 'x', fields: {} })),
    ).toBe(false)
    expect(shouldRetry(0, new ApiError(504, undefined))).toBe(true)
  })

  it('retries a proxy’s 504 page once, as only the API’s routing_timeout is never retried', () => {
    const error = new ApiError(504, '<html><body>Gateway Timeout</body></html>')
    expect(shouldRetry(0, error)).toBe(true)
    expect(shouldRetry(1, error)).toBe(false)
  })

  it('retries a network failure once', () => {
    const error = new TypeError('Failed to fetch')
    expect(shouldRetry(0, error)).toBe(true)
    expect(shouldRetry(1, error)).toBe(false)
  })
})
