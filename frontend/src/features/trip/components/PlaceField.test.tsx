import { useState } from 'react'
import { act, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  apiErrorResponse,
  deferred,
  jsonResponse,
  stubApi,
  type ApiStub,
} from '../../../test/fetchStub'
import { createTestQueryClient, renderWithProviders } from '../../../test/renderWithProviders'
import type { PlaceSuggestion } from '../../../utils/trip'
import { WAKE_RETRIES, WAKE_RETRY_DELAY_MS, registerPlaceSearchRetry } from '../api/placeSearch'
import {
  PlaceField,
  SEARCH_DEBOUNCE_MS,
  SLOW_SEARCH_NOTICE,
  SLOW_SEARCH_NOTICE_AFTER_MS,
} from './PlaceField'

const dallas = { label: 'Dallas, TX, United States', lat: 32.77663, lon: -96.79699 }
const dalhart = { label: 'Dalhart, TX, United States', lat: 36.05948, lon: -102.51325 }

function Harness({ onChange }: { onChange: (place: PlaceSuggestion | null) => void }) {
  const [value, setValue] = useState<PlaceSuggestion | null>(null)
  return (
    <PlaceField
      id="from"
      label="From"
      icon="origin"
      value={value}
      onChange={(place) => {
        setValue(place)
        onChange(place)
      }}
      onType={() => {}}
      onBlur={() => {}}
    />
  )
}

const PLACES = '/api/v1/places/'
const queryOf = (request: Request) => new URL(request.url).searchParams.get('q')
const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
// What a host may answer for a service that is still waking: a 5xx page, not the API's error envelope.
const hostPage = () =>
  new Response('<html><body>Waking up</body></html>', {
    status: 503,
    headers: { 'Content-Type': 'text/html' },
  })

function stubPlaces(results: PlaceSuggestion[] = [dallas, dalhart]): ApiStub {
  return stubApi({ '/api/v1/places/': () => jsonResponse({ results }) })
}

describe('PlaceField', () => {
  it('does not search before 3 characters and says why', async () => {
    const api = stubPlaces()
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Da')
    await pause(SEARCH_DEBOUNCE_MS + 100)

    expect(screen.getByText('Type at least 3 characters to search.')).toBeVisible()
    expect(api.requests('/api/v1/places/')).toHaveLength(0)
  })

  it('sends one request per typing pause, for the whole word typed', async () => {
    const api = stubPlaces()
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dallas')

    expect(await screen.findByRole('option', { name: dallas.label })).toBeVisible()
    const requests = api.requests('/api/v1/places/')
    expect(requests).toHaveLength(1)
    expect(requests.map(queryOf)).toEqual(['Dallas'])
  })

  it('fills the field with a picked suggestion and stops searching', async () => {
    const api = stubPlaces()
    const onChange = vi.fn()
    const { user } = renderWithProviders(<Harness onChange={onChange} />)
    const input = screen.getByRole('combobox', { name: 'From' })

    await user.type(input, 'Dal')
    await user.click(await screen.findByRole('option', { name: dallas.label }))
    await pause(SEARCH_DEBOUNCE_MS + 100)

    expect(input).toHaveValue(dallas.label)
    expect(onChange).toHaveBeenLastCalledWith(dallas)
    expect(api.requests('/api/v1/places/')).toHaveLength(1)
  })

  it('says when nothing matches', async () => {
    stubPlaces([])
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Zzyzx')

    expect(await screen.findByText('No places match “Zzyzx”.')).toBeVisible()
  })

  it('explains a failed search instead of showing an empty list', async () => {
    stubApi({ '/api/v1/places/': () => apiErrorResponse(503, 'provider_unavailable') })
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)

    await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dallas')

    expect(await screen.findByText(/Route or weather service unavailable/)).toBeVisible()
  })

  it('aborts a search that a newer one supersedes', async () => {
    const first = deferred<Response>()
    const api = stubApi({
      '/api/v1/places/': (request) =>
        queryOf(request) === 'Dal' ? first.promise : jsonResponse({ results: [dallas] }),
    })
    const { user } = renderWithProviders(<Harness onChange={vi.fn()} />)
    const input = screen.getByRole('combobox', { name: 'From' })

    await user.type(input, 'Dal')
    await waitFor(() => expect(api.requests('/api/v1/places/')).toHaveLength(1))
    await user.type(input, 'las')

    expect(await screen.findByRole('option', { name: dallas.label })).toBeVisible()
    expect(api.requests('/api/v1/places/')[0]?.signal.aborted).toBe(true)
  })

  describe('when a search is slow', () => {
    beforeEach(() => {
      vi.useFakeTimers({ shouldAdvanceTime: true })
    })
    afterEach(() => {
      vi.useRealTimers()
    })

    const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
    const renderField = (queryClient = createTestQueryClient()) =>
      renderWithProviders(<Harness onChange={vi.fn()} />, {
        queryClient,
        userOptions: { advanceTimers: vi.advanceTimersByTime },
      })
    // The place-search retry as main.tsx registers it; other tests keep the client's `retry: false`.
    const retryingClient = () => {
      const queryClient = createTestQueryClient()
      registerPlaceSearchRetry(queryClient)
      return queryClient
    }

    // Counted from the request, and a second short of the threshold so a slow runner cannot slip past it.
    async function searchUntilNotice(user: ReturnType<typeof renderField>['user'], api: ApiStub) {
      await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dal')
      await waitFor(() => expect(api.requests(PLACES)).toHaveLength(1))
      await advance(SLOW_SEARCH_NOTICE_AFTER_MS - 1_000)
      expect(screen.getByRole('status')).toHaveTextContent(/^Searching…$/)
      await advance(1_000)
    }

    it('says the server may be waking up once a search has run for the threshold, not before', async () => {
      const api = stubApi({ [PLACES]: () => new Promise<Response>(() => {}) })
      const { user } = renderField()

      await searchUntilNotice(user, api)

      expect(screen.getByRole('status')).toHaveTextContent(SLOW_SEARCH_NOTICE)
      // The notice reuses the list's own status region rather than adding a second one.
      expect(screen.getAllByRole('status')).toHaveLength(1)
    })

    it('never shows the waking notice when the results arrive in time', async () => {
      stubPlaces([dallas])
      const { user } = renderField()

      await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dal')
      expect(await screen.findByRole('option', { name: dallas.label })).toBeVisible()
      await advance(SLOW_SEARCH_NOTICE_AFTER_MS * 2)

      expect(screen.queryByText(SLOW_SEARCH_NOTICE)).not.toBeInTheDocument()
    })

    it('drops the waking notice when the slow search’s results arrive', async () => {
      const answer = deferred<Response>()
      const api = stubApi({ [PLACES]: () => answer.promise })
      const { user } = renderField()
      await searchUntilNotice(user, api)
      expect(screen.getByText(SLOW_SEARCH_NOTICE)).toBeVisible()

      answer.resolve(jsonResponse({ results: [dallas] }))

      expect(await screen.findByRole('option', { name: dallas.label })).toBeVisible()
      expect(screen.queryByText(SLOW_SEARCH_NOTICE)).not.toBeInTheDocument()
    })

    it('starts a new count when the driver changes the search during a slow one', async () => {
      const api = stubApi({ [PLACES]: () => new Promise<Response>(() => {}) })
      const { user } = renderField()
      await searchUntilNotice(user, api)
      expect(screen.getByText(SLOW_SEARCH_NOTICE)).toBeVisible()

      await user.type(screen.getByRole('combobox', { name: 'From' }), 'l')
      await waitFor(() => expect(api.requests(PLACES)).toHaveLength(2))
      expect(screen.getByRole('status')).toHaveTextContent(/^Searching…$/)
      await advance(SLOW_SEARCH_NOTICE_AFTER_MS - 1_000)
      expect(screen.getByRole('status')).toHaveTextContent(/^Searching…$/)

      await advance(1_000)
      expect(screen.getByRole('status')).toHaveTextContent(SLOW_SEARCH_NOTICE)
    })

    it('replaces the waking notice with the error once the slow search runs out of retries', async () => {
      const answer = deferred<Response>()
      const api = stubApi({ [PLACES]: () => answer.promise })
      const { user } = renderField(retryingClient())
      await searchUntilNotice(user, api)
      expect(screen.getByText(SLOW_SEARCH_NOTICE)).toBeVisible()

      answer.reject(new TypeError('Failed to fetch'))
      for (let attempt = 2; attempt <= WAKE_RETRIES + 1; attempt += 1) {
        expect(screen.getByRole('status')).toHaveTextContent(SLOW_SEARCH_NOTICE)
        await advance(WAKE_RETRY_DELAY_MS)
        await waitFor(() => expect(api.requests(PLACES)).toHaveLength(attempt))
      }

      expect(await screen.findByText(/^Can't reach the planner\./)).toBeVisible()
      expect(screen.queryByText(SLOW_SEARCH_NOTICE)).not.toBeInTheDocument()
      await advance(WAKE_RETRY_DELAY_MS * 2)
      expect(api.requests(PLACES)).toHaveLength(WAKE_RETRIES + 1)
    })

    it('keeps searching while a waking host fails requests, and shows the places once the API answers', async () => {
      const places = vi
        .fn<() => Promise<Response>>()
        .mockRejectedValueOnce(new TypeError('Failed to fetch'))
        .mockImplementationOnce(async () => hostPage())
        .mockImplementation(async () => jsonResponse({ results: [dallas] }))
      const api = stubApi({ [PLACES]: places })
      const { user } = renderField(retryingClient())

      await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dal')
      await waitFor(() => expect(api.requests(PLACES)).toHaveLength(1))
      await advance(SLOW_SEARCH_NOTICE_AFTER_MS - 1_000)
      expect(screen.getByRole('status')).toHaveTextContent(/^Searching…$/)
      await advance(1_000)
      expect(screen.getByRole('status')).toHaveTextContent(SLOW_SEARCH_NOTICE)
      expect(api.requests(PLACES)).toHaveLength(1)

      await advance(WAKE_RETRY_DELAY_MS - SLOW_SEARCH_NOTICE_AFTER_MS)
      await waitFor(() => expect(api.requests(PLACES)).toHaveLength(2))
      await advance(WAKE_RETRY_DELAY_MS - 1_000)
      expect(screen.getByRole('status')).toHaveTextContent(SLOW_SEARCH_NOTICE)

      await advance(1_000)
      expect(await screen.findByRole('option', { name: dallas.label })).toBeVisible()
      expect(api.requests(PLACES).map(queryOf)).toEqual(['Dal', 'Dal', 'Dal'])
    })

    it('stops retrying the old search when the driver changes the text', async () => {
      const api = stubApi({
        [PLACES]: (request) =>
          queryOf(request) === 'Dal'
            ? Promise.reject(new TypeError('Failed to fetch'))
            : new Promise<Response>(() => {}),
      })
      const oldRequests = () => api.requests(PLACES).filter((request) => queryOf(request) === 'Dal')
      const { user } = renderField(retryingClient())
      const input = screen.getByRole('combobox', { name: 'From' })
      await user.type(input, 'Dal')
      await waitFor(() => expect(oldRequests()).toHaveLength(1))
      await advance(WAKE_RETRY_DELAY_MS)
      await waitFor(() => expect(oldRequests()).toHaveLength(2))

      await user.type(input, 'l')
      await waitFor(() => expect(api.requests(PLACES).map(queryOf)).toContain('Dall'))
      const sent = oldRequests().length
      for (let step = 0; step < 3; step += 1) await advance(WAKE_RETRY_DELAY_MS)

      expect(oldRequests()).toHaveLength(sent)
      expect(oldRequests().every((request) => request.signal.aborted)).toBe(true)
    })
  })
})
