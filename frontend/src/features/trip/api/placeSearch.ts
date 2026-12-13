import { keepPreviousData, queryOptions, skipToken, type QueryClient } from '@tanstack/react-query'
import { api } from '../../../api/client'
import { ApiError } from '../../../api/errors'
import { shouldRetry } from '../../../lib/queryClient'

// A sleeping host can fail requests for about a minute while it wakes, so keep asking that long.
export const WAKE_RETRIES = 12
export const WAKE_RETRY_DELAY_MS = 5_000
// TanStack's default wait before the app-wide rule's single retry.
const APP_RETRY_DELAY_MS = 1_000

/** No answer from the API itself: the request was rejected, or the host answered a 5xx in its place. */
function isWakeFailure(error: unknown): boolean {
  if (!(error instanceof ApiError)) return true
  return error.status >= 500 && !error.hasEnvelope
}

/** Ride out a waking host; anything the API itself answered follows the app-wide rule. */
export function retryPlaceSearch(failureCount: number, error: unknown): boolean {
  return isWakeFailure(error) ? failureCount < WAKE_RETRIES : shouldRetry(failureCount, error)
}

export function placeSearchRetryDelay(_failureCount: number, error: unknown): number {
  return isWakeFailure(error) ? WAKE_RETRY_DELAY_MS : APP_RETRY_DELAY_MS
}

export const placeSearchKey = ['place-search'] as const

/** Key defaults rather than query options, so a test client's `retry: false` still holds elsewhere. */
export function registerPlaceSearchRetry(queryClient: QueryClient): void {
  // Both together: `retry` alone would fall back to TanStack's 1, 2, 4 s backoff and lose the minute.
  queryClient.setQueryDefaults(placeSearchKey, {
    retry: retryPlaceSearch,
    retryDelay: placeSearchRetryDelay,
  })
}

async function searchPlaces(query: string, signal: AbortSignal) {
  const { data, error, response } = await api.GET('/api/v1/places/', {
    params: { query: { q: query } },
    signal,
  })
  if (data === undefined) {
    throw new ApiError(response.status, error, response.headers.get('Retry-After'))
  }
  return data
}

/** Place suggestions for `query`; off while `query` is null. A superseded request is aborted. */
export function placeSearchOptions(query: string | null) {
  return queryOptions({
    queryKey: [...placeSearchKey, query],
    queryFn: query === null ? skipToken : ({ signal }) => searchPlaces(query, signal),
    staleTime: 10 * 60_000,
    placeholderData: keepPreviousData,
  })
}
