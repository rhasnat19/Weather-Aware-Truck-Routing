import { describe, expect, it } from 'vitest'
import { ApiError } from '../../../api/errors'
import { createTestQueryClient } from '../../../test/renderWithProviders'
import {
  WAKE_RETRIES,
  WAKE_RETRY_DELAY_MS,
  placeSearchOptions,
  placeSearchRetryDelay,
  registerPlaceSearchRetry,
  retryPlaceSearch,
} from './placeSearch'

const envelope = (code: string) => ({ code, message: `${code} message`, fields: {} })
const hostPage = '<html><body>Service waking up</body></html>'

describe('retryPlaceSearch', () => {
  it('keeps trying for about a minute, the time a sleeping host takes to wake', () => {
    expect(WAKE_RETRIES * WAKE_RETRY_DELAY_MS).toBeGreaterThanOrEqual(60_000)
  })

  it.each([
    ['a rejected request', new TypeError('Failed to fetch')],
    ['a 503 page from the host', new ApiError(503, hostPage)],
    ['a 502 with no body', new ApiError(502, undefined)],
  ])('retries %s up to the wake limit, every 5 s', (_name, error) => {
    expect(retryPlaceSearch(0, error)).toBe(true)
    expect(retryPlaceSearch(WAKE_RETRIES - 1, error)).toBe(true)
    expect(retryPlaceSearch(WAKE_RETRIES, error)).toBe(false)
    expect(placeSearchRetryDelay(0, error)).toBe(WAKE_RETRY_DELAY_MS)
    expect(placeSearchRetryDelay(WAKE_RETRIES - 1, error)).toBe(WAKE_RETRY_DELAY_MS)
  })

  it.each([
    ['an enveloped 400', new ApiError(400, envelope('validation_error'))],
    ['an enveloped 429', new ApiError(429, envelope('throttled'), '30')],
    ['a 404 page from the host', new ApiError(404, hostPage)],
  ])('never retries %s', (_name, error) => {
    expect(retryPlaceSearch(0, error)).toBe(false)
  })

  it('leaves an error the API itself sent to the app-wide rule: one retry, a second later', () => {
    const error = new ApiError(503, envelope('provider_unavailable'))

    expect(retryPlaceSearch(0, error)).toBe(true)
    expect(retryPlaceSearch(1, error)).toBe(false)
    expect(placeSearchRetryDelay(0, error)).toBe(1_000)
  })
})

describe('registerPlaceSearchRetry', () => {
  it('gives place searches the wake retry and its delay; a client without it gives neither', () => {
    const { queryKey } = placeSearchOptions('Dal')
    const registered = createTestQueryClient()
    registerPlaceSearchRetry(registered)

    expect(registered.getQueryDefaults(queryKey)).toEqual({
      retry: retryPlaceSearch,
      retryDelay: placeSearchRetryDelay,
    })
    expect(registered.getQueryDefaults(['health'])).toEqual({})
    expect(createTestQueryClient().getQueryDefaults(queryKey)).toEqual({})
  })
})
