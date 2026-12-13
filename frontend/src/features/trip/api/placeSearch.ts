import { keepPreviousData, queryOptions, skipToken } from '@tanstack/react-query'
import { api } from '../../../api/client'
import { ApiError } from '../../../api/errors'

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
    queryKey: ['place-search', query],
    queryFn: query === null ? skipToken : ({ signal }) => searchPlaces(query, signal),
    staleTime: 10 * 60_000,
    placeholderData: keepPreviousData,
  })
}
