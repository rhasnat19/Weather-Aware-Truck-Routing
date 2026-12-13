import { CancelledError } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'
import { jsonResponse, stubApi } from '../../../test/fetchStub'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { createTestQueryClient } from '../../../test/renderWithProviders'
import type { RoutePlanRequest } from '../../../utils/trip'
import { routePlanOptions } from './routePlan'

const PLAN = '/api/v1/routes/plan/'

const request: RoutePlanRequest = {
  origin: { lat: 41.87811, lon: -87.6298 },
  destination: { lat: 38.627, lon: -90.1994 },
  departure_time: '2026-12-14T06:00:00-06:00',
  load_weight_lb: 42_000,
  checkpoint_interval_miles: 25,
}

function nextTask(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0))
}

describe('routePlanOptions', () => {
  it('sends nothing when the run is cancelled before the next task', async () => {
    const api = stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    const queryClient = createTestQueryClient()
    const options = routePlanOptions(request)

    const run = queryClient.fetchQuery(options)
    await queryClient.cancelQueries({ queryKey: options.queryKey })

    await expect(run).rejects.toBeInstanceOf(CancelledError)
    await nextTask()
    expect(api.fetchMock).not.toHaveBeenCalled()
  })

  it('sends the request exactly once on a normal run', async () => {
    const api = stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    const queryClient = createTestQueryClient()

    await expect(queryClient.fetchQuery(routePlanOptions(request))).resolves.toEqual(
      planRecommended,
    )
    expect(api.requests(PLAN)).toHaveLength(1)
  })
})
