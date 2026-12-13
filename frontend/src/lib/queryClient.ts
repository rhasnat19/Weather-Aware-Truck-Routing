import { QueryClient, type DefaultOptions } from '@tanstack/react-query'
import { ApiError } from '../api/errors'

// One retry: the API already retries its providers, and every plan request counts against its per-minute limit.
export const MAX_RETRIES = 1

/** Never retry a 4xx or a router timeout, as both fail again; retry other failures once. */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false
  if (error instanceof ApiError && error.code === 'routing_timeout') return false
  return failureCount < MAX_RETRIES
}

export const queryDefaults = {
  staleTime: 60_000,
  refetchOnWindowFocus: false,
  retry: shouldRetry,
} satisfies DefaultOptions['queries']

export function createQueryClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: queryDefaults } })
}
