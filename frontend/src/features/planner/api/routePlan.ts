import { keepPreviousData, queryOptions, skipToken, type QueryClient } from '@tanstack/react-query'
import { api } from '../../../api/client'
import { ApiError } from '../../../api/errors'
import type { RoutePlanRequest } from '../../../utils/trip'

// StrictMode's dev remount cancels the first run within this task; waiting one task keeps it off the server.
async function afterCurrentTask(signal: AbortSignal): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0))
  signal.throwIfAborted()
}

async function planRoutes(request: RoutePlanRequest, signal: AbortSignal) {
  await afterCurrentTask(signal)
  const { data, error, response } = await api.POST('/api/v1/routes/plan/', {
    body: request,
    signal,
  })
  if (data === undefined) {
    throw new ApiError(response.status, error, response.headers.get('Retry-After'))
  }
  return data
}

const ROUTE_PLAN = 'route-plan'

/** The plan for one request, keyed by the whole request. */
export function routePlanOptions(request: RoutePlanRequest | null) {
  return queryOptions({
    queryKey: [ROUTE_PLAN, request],
    queryFn: request === null ? skipToken : ({ signal }) => planRoutes(request, signal),
    // A plan is for one fixed departure, so it never goes stale: no refetch on mount or reconnect.
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })
}

/** Drops every cached plan, so a submitted trip is always planned afresh; load chips reuse plans fetched after it. */
export function forgetRoutePlans(queryClient: QueryClient): void {
  queryClient.removeQueries({ queryKey: [ROUTE_PLAN] })
}
