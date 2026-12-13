import { queryOptions } from '@tanstack/react-query'
import { api } from '../../../api/client'
import { ApiError } from '../../../api/errors'

async function fetchHealth(signal: AbortSignal) {
  const { data, error, response } = await api.GET('/api/v1/health/', { signal })
  if (data === undefined) throw new ApiError(response.status, error)
  return data
}

export const healthOptions = queryOptions({
  queryKey: ['health'],
  queryFn: ({ signal }) => fetchHealth(signal),
})
