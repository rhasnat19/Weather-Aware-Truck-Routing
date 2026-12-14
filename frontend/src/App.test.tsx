import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { healthOptions } from './features/health/api/health'
import { OVER_GROSS_LIMIT_MESSAGE } from './features/trip/utils/tripDraft'
import { planRecommended } from './test/fixtures/planRecommended'
import { apiErrorResponse, jsonResponse, stubApi } from './test/fetchStub'
import { FakeMap, resetMapLibreMock } from './test/maplibreMock'
import { renderWithProviders } from './test/renderWithProviders'

// jsdom has no WebGL; the planner loads the real map module, which gets this stand-in.
vi.mock('maplibre-gl', () => import('./test/maplibreMock'))

const PLAN = '/api/v1/routes/plan/'
const HEALTH = '/api/v1/health/'
const dallas = { label: 'Dallas, TX, United States', lat: 32.77663, lon: -96.79699 }
const chicago = { label: 'Chicago, IL, United States', lat: 41.87811, lon: -87.6298 }

interface BackendStub {
  plan?: () => Response
  health?: () => Response | Promise<Response>
}

function stubBackend({
  plan = () => jsonResponse(planRecommended),
  health = () => jsonResponse({ status: 'ok', version: 'abc123' }),
}: BackendStub = {}) {
  return stubApi({
    [HEALTH]: health,
    '/api/v1/places/': (request) => {
      const q = new URL(request.url).searchParams.get('q') ?? ''
      return jsonResponse({ results: q.startsWith('Chi') ? [chicago] : [dallas] })
    },
    [PLAN]: plan,
  })
}

// The places answer at once; only the health check misbehaves.
function stubHealth(health: () => Promise<Response>) {
  return stubApi({
    [HEALTH]: health,
    '/api/v1/places/': () => jsonResponse({ results: [dallas] }),
  })
}

// Name and load are pasted, as these tests are not about typing; the places are typed to drive the search.
async function fillAndSubmit(user: UserEvent) {
  await user.click(screen.getByRole('textbox', { name: 'Your name (optional)' }))
  await user.paste('Jordan Rivera')
  await user.type(screen.getByRole('combobox', { name: 'From' }), 'Dal')
  await user.click(await screen.findByRole('option', { name: dallas.label }))
  await user.type(screen.getByRole('combobox', { name: 'To' }), 'Chi')
  await user.click(await screen.findByRole('option', { name: chicago.label }))
  fireEvent.change(screen.getByLabelText(/^Departure/), { target: { value: '2026-12-14T06:00' } })
  await user.click(screen.getByRole('textbox', { name: 'Load weight (lb)' }))
  await user.paste('42000')
  await user.click(screen.getByRole('button', { name: /Find my safest route/ }))
}

describe('App', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 11, 13, 9, 7))
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('plans the submitted trip with an offset departure, and never sends the name', async () => {
    const api = stubBackend()
    const { user } = renderWithProviders(<App />)

    await fillAndSubmit(user)

    await waitFor(() => expect(api.requests(PLAN)).toHaveLength(1))
    const request = api.requests(PLAN)[0]
    const raw = (await request?.clone().text()) ?? ''
    const body: unknown = JSON.parse(raw)
    expect(request?.method).toBe('POST')
    expect(body).toEqual({
      origin: { lat: dallas.lat, lon: dallas.lon },
      destination: { lat: chicago.lat, lon: chicago.lon },
      departure_time: expect.stringMatching(/^2026-12-14T06:00:00[+-]\d{2}:\d{2}$/),
      load_weight_lb: 42000,
      checkpoint_interval_miles: 25,
    })
    const departure = (body as { departure_time: string }).departure_time
    expect(new Date(departure).getTime()).toBe(new Date(2026, 11, 14, 6).getTime())
    expect(raw).not.toContain('Jordan')

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    expect(screen.getByText('Jordan Rivera')).toBeVisible()
  })

  it('returns to the form with the trip’s values when the driver edits the trip', async () => {
    stubBackend()
    const { user } = renderWithProviders(<App />)
    await fillAndSubmit(user)
    await screen.findByRole('heading', { level: 1 })

    await user.click(screen.getByRole('button', { name: 'Edit trip' }))

    expect(screen.getByRole('heading', { name: 'Where are you headed?' })).toHaveFocus()
    expect(screen.getByRole('textbox', { name: 'Your name (optional)' })).toHaveValue(
      'Jordan Rivera',
    )
    expect(screen.getByRole('combobox', { name: 'From' })).toHaveValue(dallas.label)
    expect(screen.getByRole('combobox', { name: 'To' })).toHaveValue(chicago.label)
    expect(screen.getByLabelText(/^Departure/)).toHaveValue('2026-12-14T06:00')
    expect(screen.getByRole('textbox', { name: 'Load weight (lb)' })).toHaveValue('42000')
  })

  it('shows the API’s field errors beside the form fields after "Edit trip"', async () => {
    const message = OVER_GROSS_LIMIT_MESSAGE
    stubBackend({
      plan: () =>
        apiErrorResponse(400, 'validation_error', { fields: { load_weight_lb: [message] } }),
    })
    const { user } = renderWithProviders(<App />)
    await fillAndSubmit(user)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(`Load weight: ${message}`)
    await user.click(within(alert).getByRole('button', { name: 'Edit trip' }))

    expect(screen.getByRole('textbox', { name: 'Load weight (lb)' })).toHaveAccessibleDescription(
      message,
    )
  })

  it('asks the server again when the same trip is submitted after "Edit trip"', async () => {
    const api = stubBackend()
    const { user } = renderWithProviders(<App />)
    await fillAndSubmit(user)
    await screen.findByRole('heading', { level: 1 })
    expect(api.requests(PLAN)).toHaveLength(1)

    await user.click(screen.getByRole('button', { name: 'Edit trip' }))
    await user.click(screen.getByRole('button', { name: /Find my safest route/ }))

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    await waitFor(() => expect(api.requests(PLAN)).toHaveLength(2))
  })

  it('reuses a load’s plan fetched since the submit when its chip is picked again', async () => {
    const api = stubBackend()
    const { user } = renderWithProviders(<App />)
    await fillAndSubmit(user)
    await screen.findByRole('heading', { level: 1 })

    await user.click(screen.getByRole('button', { name: '25,000' }))
    await waitFor(() => expect(api.requests(PLAN)).toHaveLength(2))
    await waitFor(() =>
      expect(screen.getByRole('button', { name: '25,000' })).toHaveAttribute(
        'aria-pressed',
        'true',
      ),
    )
    await user.click(screen.getByRole('button', { name: '42,000' }))
    // A plan request waits one task before it is sent, so let one pass before counting.
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)))

    expect(screen.getByRole('heading', { level: 1 })).toBeVisible()
    expect(screen.queryByText(/^Showing the/)).not.toBeInTheDocument()
    expect(api.requests(PLAN)).toHaveLength(2)
  })

  it('sends one plan request per submit under StrictMode', async () => {
    const api = stubBackend()
    const { user } = renderWithProviders(<App />, { reactStrictMode: true })

    await fillAndSubmit(user)

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    expect(api.requests(PLAN)).toHaveLength(1)

    await user.click(screen.getByRole('button', { name: 'Edit trip' }))
    await user.click(screen.getByRole('button', { name: /Find my safest route/ }))

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)))
    expect(api.requests(PLAN)).toHaveLength(2)
  })

  it('loads the map lazily and keeps one map instance through expand and close', async () => {
    resetMapLibreMock()
    stubBackend()
    const { user } = renderWithProviders(<App />)
    expect(FakeMap.instances).toHaveLength(0)
    await fillAndSubmit(user)

    await waitFor(() => expect(FakeMap.instances).toHaveLength(1))
    const [map] = FakeMap.instances
    if (!map) throw new Error('No map was created')
    act(() => map.load())
    await user.click(screen.getByRole('button', { name: 'Expand map to a side panel' }))
    await user.click(screen.getByRole('button', { name: 'Close' }))

    expect(FakeMap.instances).toHaveLength(1)
    expect(map.removed).toBe(false)
    expect(map.resize).toHaveBeenCalled()
  })

  describe('waking the API', () => {
    it('sends one health request when the trip form opens, under StrictMode too', async () => {
      const api = stubBackend()
      renderWithProviders(<App />, { reactStrictMode: true })

      expect(screen.getByRole('heading', { name: 'Where are you headed?' })).toBeVisible()
      await waitFor(() => expect(api.requests(HEALTH)).toHaveLength(1))
      await act(() => new Promise((resolve) => setTimeout(resolve, 0)))
      expect(api.requests(HEALTH)).toHaveLength(1)
    })

    it('reuses that health answer for the planner’s API status', async () => {
      const api = stubBackend()
      const { user } = renderWithProviders(<App />)
      await waitFor(() => expect(api.requests(HEALTH)).toHaveLength(1))

      await fillAndSubmit(user)

      expect(await screen.findByText('API online · abc123')).toBeVisible()
      expect(api.requests(HEALTH)).toHaveLength(1)
    })

    it('lets the planner’s API status recover when that health request failed', async () => {
      const health = vi
        .fn<() => Promise<Response>>()
        .mockRejectedValueOnce(new TypeError('Failed to fetch'))
        .mockImplementation(async () => jsonResponse({ status: 'ok', version: 'abc123' }))
      const api = stubBackend({ health })
      const { user, queryClient } = renderWithProviders(<App />)
      await waitFor(() =>
        expect(queryClient.getQueryState(healthOptions.queryKey)?.status).toBe('error'),
      )

      await fillAndSubmit(user)

      expect(await screen.findByText('API online · abc123')).toBeVisible()
      expect(api.requests(HEALTH)).toHaveLength(2)
    })

    it('shows nothing on the trip form when the health request fails, and the form still works', async () => {
      stubHealth(() => Promise.reject(new TypeError('Failed to fetch')))
      const { user, queryClient } = renderWithProviders(<App />)
      await waitFor(() =>
        expect(queryClient.getQueryState(healthOptions.queryKey)?.status).toBe('error'),
      )

      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(screen.queryByRole('status')).not.toBeInTheDocument()
      const from = screen.getByRole('combobox', { name: 'From' })
      await user.type(from, 'Dal')
      await user.click(await screen.findByRole('option', { name: dallas.label }))
      expect(from).toHaveValue(dallas.label)
    })

    it('shows nothing on the trip form while the health request never answers, and the form still works', async () => {
      const api = stubHealth(() => new Promise<Response>(() => {}))
      const { user } = renderWithProviders(<App />)
      await waitFor(() => expect(api.requests(HEALTH)).toHaveLength(1))

      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(screen.queryByRole('status')).not.toBeInTheDocument()
      const from = screen.getByRole('combobox', { name: 'From' })
      await user.type(from, 'Dal')
      await user.click(await screen.findByRole('option', { name: dallas.label }))
      expect(from).toHaveValue(dallas.label)
    })
  })
})
