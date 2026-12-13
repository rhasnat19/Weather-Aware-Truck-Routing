import { useState } from 'react'
import { QueryClient, onlineManager } from '@tanstack/react-query'
import { act, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ApiFieldErrors } from '../../../api/errors'
import type { components } from '../../../api/schema'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { planTwoRoutes } from '../../../test/fixtures/planTwoRoutes'
import { apiErrorResponse, deferred, jsonResponse, stubApi } from '../../../test/fetchStub'
import { queryDefaults } from '../../../lib/queryClient'
import { renderWithProviders } from '../../../test/renderWithProviders'
import { formatDateTime, formatLoad, formatTimeZoneName } from '../../../utils/format'
import type { Trip } from '../../../utils/trip'
import { PLAY_STEP_MS } from '../utils/forecastHour'
import {
  LONG_TRIP_NOTICE,
  LONG_TRIP_NOTICE_AFTER_MS,
  WAKE_NOTICE,
  WAKE_NOTICE_AFTER_MS,
} from './PlanLoading'
import { PlannerScreen } from './PlannerScreen'

type RoutePlanRequest = components['schemas']['RoutePlanRequest']

const PLAN = '/api/v1/routes/plan/'

const trip: Trip = {
  driverName: 'Jordan Rivera',
  origin: { label: 'Chicago, IL, United States', lat: 41.87811, lon: -87.6298 },
  destination: { label: 'St. Louis, MO, United States', lat: 38.627, lon: -90.1994 },
  departureTime: '2026-12-14T06:00:00-06:00',
  loadWeightLb: 30_000, // not a preset chip
  intervalMiles: 25,
}

function Harness({
  onEditTrip = vi.fn(),
}: {
  onEditTrip?: (errors: ApiFieldErrors | null) => void
}) {
  const [current, setCurrent] = useState(trip)
  return (
    <PlannerScreen
      trip={current}
      onTripChange={setCurrent}
      onEditTrip={onEditTrip}
      statusChip={null}
      renderMap={({ plan, selectedRouteId, onSelectRoute }) => (
        <div>
          <p>{`Map slot for Route ${selectedRouteId}`}</p>
          {plan.routes.map((route) => (
            <button key={route.id} type="button" onClick={() => onSelectRoute(route.id)}>
              {`Map: select Route ${route.id}`}
            </button>
          ))}
        </div>
      )}
    />
  )
}

/** The visible status line that holds this text (the planner also has a hidden one for the verdict). */
function statusWith(text: RegExp): HTMLElement {
  const status = screen.getAllByRole('status').find((element) => text.test(element.textContent))
  if (!status) throw new Error(`No status says ${String(text)}`)
  return status
}

/** The always-mounted, visually hidden status that announces each verdict. */
function announcer(): HTMLElement {
  const first = screen.getByRole('main').firstElementChild
  if (!(first instanceof HTMLElement) || first.getAttribute('role') !== 'status') {
    throw new Error('The verdict announcer should be the first thing in main')
  }
  return first
}

/** The results wrapper that is dimmed and made inert while another load's plan stands in. */
function results(): HTMLElement {
  const wrapper = screen.getByText(/^Map slot for Route/).closest<HTMLElement>('[aria-busy]')
  if (!wrapper) throw new Error('No results wrapper')
  return wrapper
}

const nextTask = () => act(() => new Promise((resolve) => setTimeout(resolve, 0)))

async function bodyOf(request: Request | undefined): Promise<RoutePlanRequest> {
  if (!request) throw new Error('No plan request was sent')
  return (await request.clone().json()) as RoutePlanRequest
}

describe('PlannerScreen', () => {
  afterEach(() => {
    vi.useRealTimers()
    onlineManager.setOnline(true)
  })

  it('shows skeletons, then says long trips take longer, then that the server may be waking up', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    stubApi({ [PLAN]: () => new Promise<Response>(() => {}) })
    renderWithProviders(<Harness />)

    const status = statusWith(/Checking each route against the forecast/)
    expect(status.parentElement).toHaveAttribute('aria-busy', 'true')
    // A second short of each delay, so a slow runner cannot slip past it.
    await act(() => vi.advanceTimersByTimeAsync(LONG_TRIP_NOTICE_AFTER_MS - 1_000))
    expect(screen.queryByText(LONG_TRIP_NOTICE)).not.toBeInTheDocument()
    expect(screen.queryByText(WAKE_NOTICE)).not.toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(1_000))
    expect(status).toHaveTextContent(LONG_TRIP_NOTICE)
    expect(screen.queryByText(WAKE_NOTICE)).not.toBeInTheDocument()

    await act(() =>
      vi.advanceTimersByTimeAsync(WAKE_NOTICE_AFTER_MS - LONG_TRIP_NOTICE_AFTER_MS - 1_000),
    )
    expect(status).toHaveTextContent(LONG_TRIP_NOTICE)
    expect(screen.queryByText(WAKE_NOTICE)).not.toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(1_000))
    expect(status).toHaveTextContent(WAKE_NOTICE)
    expect(screen.queryByText(LONG_TRIP_NOTICE)).not.toBeInTheDocument()
  })

  it('shows the four regions of a plan once it arrives', async () => {
    stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    renderWithProviders(<Harness />)

    const recommended = planRecommended.recommendation.route_id
    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    expect(screen.getByRole('region', { name: 'Your routes, best first' })).toBeVisible()
    expect(screen.getByRole('region', { name: 'Forecast along your routes' })).toBeVisible()
    expect(
      screen.getByRole('region', {
        name: `Checkpoints on Route ${recommended}, every ${planRecommended.checkpoint_interval_miles} mi`,
      }),
    ).toBeVisible()
    expect(screen.getByText(`Map slot for Route ${recommended}`)).toBeVisible()
  })

  it('sends one plan request when it opens under StrictMode', async () => {
    const api = stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    // StrictMode around the providers too, as in main.tsx; nested below them it does not remount.
    renderWithProviders(<Harness />, { reactStrictMode: true })

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    expect(api.requests(PLAN)).toHaveLength(1)
  })

  it('shows the trip, its departure line and the driver’s name', async () => {
    stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    renderWithProviders(<Harness />)

    const departs = `Departs ${formatDateTime(trip.departureTime)} ·`
    const zone = `times in your time zone (${formatTimeZoneName(trip.departureTime)}) ·`
    const line = screen.getByText(departs).parentElement
    expect(line).toHaveTextContent(`${departs} ${zone} weather checked every 25 mi`)
    // The line breaks only between its three parts.
    for (const part of [departs, zone, 'weather checked every 25 mi']) {
      expect(screen.getByText(part)).toHaveStyle({ whiteSpace: 'nowrap' })
    }
    expect(screen.getByText('Jordan Rivera')).toBeVisible()
    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
  })

  it('titles the trip with the short place names, leaving out the country', async () => {
    stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    renderWithProviders(<Harness />)
    await screen.findByRole('heading', { level: 1 })

    expect(screen.queryByText(/United States/)).not.toBeInTheDocument()
    expect(document.title).toBe('Chicago, IL to St. Louis, MO · Weather-Aware Truck Routing')
  })

  it('re-plans with the new load when a load chip is picked, keeping the old plan visible meanwhile', async () => {
    const second = deferred<Response>()
    let calls = 0
    const api = stubApi({
      [PLAN]: () => {
        calls += 1
        return calls === 1 ? jsonResponse(planRecommended) : second.promise
      },
    })
    const { user } = renderWithProviders(<Harness />)
    await screen.findByRole('heading', { level: 1 })

    await user.click(screen.getByRole('button', { name: formatLoad(38_000) }))

    await waitFor(() => expect(api.requests(PLAN)).toHaveLength(2))
    const [first, replan] = await Promise.all(api.requests(PLAN).map(bodyOf))
    expect(replan).toEqual({ ...first, load_weight_lb: 38_000 })
    expect(planRecommended.load_weight_lb).not.toBe(38_000)
    const waiting = `Showing the ${formatLoad(planRecommended.load_weight_lb)} lb plan until the 38,000 lb plan arrives…`
    const status = statusWith(/Showing the/)
    expect(status).toHaveTextContent(waiting)
    expect(status.closest('[inert]')).toBeNull()
    expect(results()).toHaveAttribute('inert')
    expect(results()).toHaveAttribute('aria-busy', 'true')
    expect(results()).toHaveStyle({ opacity: '0.45' })

    second.resolve(jsonResponse({ ...planRecommended, load_weight_lb: 38_000 }))

    await waitFor(() => expect(status).toBeEmptyDOMElement())
    expect(results()).not.toHaveAttribute('inert')
    expect(results()).toHaveStyle({ opacity: '1' })
    expect(screen.getByRole('button', { name: '38,000' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('announces each verdict through one hidden status, again after a re-plan', async () => {
    const second = deferred<Response>()
    let calls = 0
    stubApi({
      [PLAN]: () => {
        calls += 1
        return calls === 1 ? jsonResponse(planRecommended) : second.promise
      },
    })
    const { user } = renderWithProviders(<Harness />)
    const live = announcer()
    expect(live).toBeEmptyDOMElement()

    const title = `Take Route ${planRecommended.recommendation.route_id}, Jordan.`
    await waitFor(() => expect(live).toHaveTextContent(title))
    expect(screen.getByRole('heading', { level: 1, name: title })).toBeVisible()

    await user.click(screen.getByRole('button', { name: formatLoad(38_000) }))
    expect(live).toBeEmptyDOMElement()

    second.resolve(jsonResponse({ ...planRecommended, load_weight_lb: 38_000 }))
    await waitFor(() => expect(live).toHaveTextContent(title))
    expect(announcer()).toBe(live)
  })

  it('stops forecast playback when a load chip starts a re-plan', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const second = deferred<Response>()
    let calls = 0
    stubApi({
      [PLAN]: () => {
        calls += 1
        return calls === 1 ? jsonResponse(planRecommended) : second.promise
      },
    })
    const { user } = renderWithProviders(<Harness />, {
      userOptions: { advanceTimers: vi.advanceTimersByTime },
    })
    await screen.findByRole('heading', { level: 1 })
    const slider = screen.getByRole('slider', { name: 'Forecast hour' })

    await user.click(screen.getByRole('button', { name: /^Play the forecast/ }))
    await act(() => vi.advanceTimersByTimeAsync(PLAY_STEP_MS * 2))
    const playedTo = Number(slider.getAttribute('aria-valuenow'))
    expect(playedTo).toBeGreaterThan(0)

    await user.click(screen.getByRole('button', { name: formatLoad(38_000) }))
    await act(() => vi.advanceTimersByTimeAsync(PLAY_STEP_MS * 4))

    expect(slider).toHaveAttribute('aria-valuenow', String(playedTo))
    expect(screen.getByRole('button', { name: /^Play the forecast/ })).toBeInTheDocument()

    second.resolve(jsonResponse({ ...planRecommended, load_weight_lb: 38_000 }))
    await waitFor(() => expect(results()).not.toHaveAttribute('inert'))
    await act(() => vi.advanceTimersByTimeAsync(PLAY_STEP_MS * 3))
    expect(screen.getByRole('slider', { name: 'Forecast hour' })).toHaveAttribute(
      'aria-valuenow',
      '0',
    )
    expect(screen.getByRole('button', { name: /^Play the forecast/ })).toBeInTheDocument()
  })

  it('says the device is offline while the first plan waits, and loads it on reconnect', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    onlineManager.setOnline(false)
    const api = stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    renderWithProviders(<Harness />)

    const status = await waitFor(() => statusWith(/offline/))
    expect(status).toHaveTextContent(
      'You’re offline. Your plan will load as soon as you’re back online.',
    )
    await act(() => vi.advanceTimersByTimeAsync(WAKE_NOTICE_AFTER_MS))
    expect(screen.queryByText(LONG_TRIP_NOTICE)).not.toBeInTheDocument()
    expect(screen.queryByText(WAKE_NOTICE)).not.toBeInTheDocument()
    expect(api.requests(PLAN)).toHaveLength(0)

    act(() => onlineManager.setOnline(true))

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    expect(api.requests(PLAN)).toHaveLength(1)
  })

  it('counts the slow-plan waits only while a request can be in flight, not while offline', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    onlineManager.setOnline(false)
    stubApi({ [PLAN]: () => new Promise<Response>(() => {}) })
    renderWithProviders(<Harness />)
    await waitFor(() => statusWith(/offline/))

    await act(() => vi.advanceTimersByTimeAsync(WAKE_NOTICE_AFTER_MS + 2_000))
    act(() => onlineManager.setOnline(true))

    const status = await waitFor(() => statusWith(/Checking each route/))
    expect(screen.queryByText(LONG_TRIP_NOTICE)).not.toBeInTheDocument()
    expect(screen.queryByText(WAKE_NOTICE)).not.toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(LONG_TRIP_NOTICE_AFTER_MS))
    expect(status).toHaveTextContent(LONG_TRIP_NOTICE)

    await act(() => vi.advanceTimersByTimeAsync(WAKE_NOTICE_AFTER_MS - LONG_TRIP_NOTICE_AFTER_MS))
    expect(status).toHaveTextContent(WAKE_NOTICE)
  })

  it('says so when a load chip is tapped offline, keeping the old plan dimmed', async () => {
    stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    const { user } = renderWithProviders(<Harness />)
    await screen.findByRole('heading', { level: 1 })

    act(() => onlineManager.setOnline(false))
    await user.click(screen.getByRole('button', { name: formatLoad(38_000) }))

    expect(
      await screen.findByText(
        `You’re offline. Showing the ${formatLoad(planRecommended.load_weight_lb)} lb plan until the 38,000 lb plan arrives…`,
      ),
    ).toBeVisible()
    expect(results()).toHaveAttribute('inert')
  })

  it('never refetches a plan in the background: not on reconnect, not on a later mount', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    const { queryClient, unmount } = renderWithProviders(<Harness />)
    await screen.findByRole('heading', { level: 1 })

    await act(() => vi.advanceTimersByTimeAsync(60 * 60_000))
    act(() => {
      onlineManager.setOnline(false)
      onlineManager.setOnline(true)
    })
    await nextTask()
    expect(api.requests(PLAN)).toHaveLength(1)

    unmount()
    renderWithProviders(<Harness />, { queryClient })
    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    await nextTask()
    expect(api.requests(PLAN)).toHaveLength(1)
  })

  it('shows the full error when another load fails, and the old plan dimmed while retrying', async () => {
    const third = deferred<Response>()
    let calls = 0
    stubApi({
      [PLAN]: () => {
        calls += 1
        if (calls === 1) return jsonResponse(planRecommended)
        if (calls === 2) return apiErrorResponse(503, 'provider_unavailable')
        return third.promise
      },
    })
    const { user } = renderWithProviders(<Harness />)
    await screen.findByRole('heading', { level: 1 })

    await user.click(screen.getByRole('button', { name: formatLoad(38_000) }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Route or weather service unavailable')
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument()

    await user.click(within(alert).getByRole('button', { name: 'Try again' }))

    expect(
      await screen.findByText(/^Showing the .* lb plan until the 38,000 lb plan arrives/),
    ).toBeVisible()
    expect(results()).toHaveAttribute('inert')

    third.resolve(jsonResponse({ ...planRecommended, load_weight_lb: 38_000 }))
    await waitFor(() => expect(results()).not.toHaveAttribute('inert'))
  })

  it('starts each new plan at its recommended route, but keeps a pick while re-planning', async () => {
    const second = deferred<Response>()
    let calls = 0
    stubApi({
      [PLAN]: () => {
        calls += 1
        return calls === 1 ? jsonResponse(planRecommended) : second.promise
      },
    })
    const { user } = renderWithProviders(<Harness />)
    const recommended = planRecommended.recommendation.route_id
    const other = planRecommended.routes.find((route) => route.id !== recommended)
    if (!other) throw new Error('The fixture needs a second route')

    await user.click(await screen.findByRole('button', { name: `Map: select Route ${other.id}` }))
    expect(screen.getByText(`Map slot for Route ${other.id}`)).toBeVisible()

    await user.click(screen.getByRole('button', { name: formatLoad(38_000) }))
    expect(screen.getByText(`Map slot for Route ${other.id}`)).toBeVisible()

    second.resolve(jsonResponse(planRecommended))
    expect(await screen.findByText(`Map slot for Route ${recommended}`)).toBeVisible()
  })

  it('keeps the entered load as a chip after a preset is picked', async () => {
    stubApi({ [PLAN]: () => jsonResponse(planRecommended) })
    const { user } = renderWithProviders(<Harness />)
    const group = screen.getByRole('group', { name: 'Load (lb)' })
    expect(
      within(group)
        .getAllByRole('button')
        .map((chip) => chip.textContent),
    ).toEqual(['25,000', '30,000', '38,000', '42,000'])

    await user.click(within(group).getByRole('button', { name: '42,000' }))

    expect(within(group).getByRole('button', { name: '30,000' })).toBeVisible()
    expect(within(group).getByRole('button', { name: '42,000' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('works with a two-route plan', async () => {
    stubApi({ [PLAN]: () => jsonResponse(planTwoRoutes) })
    renderWithProviders(<Harness />)

    expect(await screen.findByRole('region', { name: 'Your routes, best first' })).toBeVisible()
    expect(
      screen.getByText(`Map slot for Route ${planTwoRoutes.recommendation.route_id}`),
    ).toBeVisible()
  })

  it('says so when no routes come back', async () => {
    stubApi({ [PLAN]: () => jsonResponse({ ...planRecommended, routes: [] }) })
    renderWithProviders(<Harness />)

    expect(await screen.findByText('No routes came back for this trip')).toBeVisible()
  })

  it('lists validation errors by field and sends them back with "Edit trip"', async () => {
    const fields = { departure_time: ['Departure must be within 14 days.'] }
    stubApi({ [PLAN]: () => apiErrorResponse(400, 'validation_error', { fields }) })
    const onEditTrip = vi.fn()
    const { user } = renderWithProviders(<Harness onEditTrip={onEditTrip} />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Some trip details need fixing')
    expect(alert).toHaveTextContent('Departure: Departure must be within 14 days.')

    await user.click(within(alert).getByRole('button', { name: 'Edit trip' }))
    expect(onEditTrip).toHaveBeenCalledWith(fields)
  })

  it('offers "Edit trip" when no truck route exists', async () => {
    stubApi({ [PLAN]: () => apiErrorResponse(400, 'no_route_found') })
    const onEditTrip = vi.fn()
    const { user } = renderWithProviders(<Harness onEditTrip={onEditTrip} />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('No truck route found')
    await user.click(within(alert).getByRole('button', { name: 'Edit trip' }))
    expect(onEditTrip).toHaveBeenCalledWith(null)
  })

  it('suggests a wider interval when the trip is too long, and re-plans with it', async () => {
    let calls = 0
    const api = stubApi({
      [PLAN]: () => {
        calls += 1
        return calls === 1 ? apiErrorResponse(400, 'trip_too_long') : jsonResponse(planRecommended)
      },
    })
    const { user } = renderWithProviders(<Harness />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Too many weather checks for this trip')
    await user.click(within(alert).getByRole('button', { name: 'Check every 50 mi' }))

    await waitFor(() => expect(api.requests(PLAN)).toHaveLength(2))
    expect((await bodyOf(api.requests(PLAN)[1])).checkpoint_interval_miles).toBe(50)
  })

  it('asks the driver to wait after a throttle, with the server’s wait time', async () => {
    stubApi({
      [PLAN]: () => apiErrorResponse(429, 'throttled', { headers: { 'Retry-After': '20' } }),
    })
    renderWithProviders(<Harness />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Too many requests')
    expect(alert).toHaveTextContent('about 20 seconds')
    expect(within(alert).getByRole('button', { name: 'Try again' })).toBeVisible()
  })

  it.each([
    ['provider_unavailable', 503, 'Route or weather service unavailable'],
    ['provider_bad_response', 502, 'A data provider sent a bad answer'],
  ])('offers "Try again" for %s and sends the same request again', async (code, status, title) => {
    let calls = 0
    const api = stubApi({
      [PLAN]: () => {
        calls += 1
        return calls === 1 ? apiErrorResponse(status, code) : jsonResponse(planRecommended)
      },
    })
    const { user } = renderWithProviders(<Harness />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(title)
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    const [first, retry] = await Promise.all(api.requests(PLAN).map(bodyOf))
    expect(retry).toEqual(first)
  })

  it('explains a router timeout, with "Edit trip" first and "Try again" second', async () => {
    let calls = 0
    const api = stubApi({
      [PLAN]: () => {
        calls += 1
        return calls === 1
          ? apiErrorResponse(504, 'routing_timeout')
          : jsonResponse(planRecommended)
      },
    })
    const onEditTrip = vi.fn()
    const { user } = renderWithProviders(<Harness onEditTrip={onEditTrip} />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('The routes took too long to work out')
    expect(
      within(alert)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual(['Edit trip', 'Try again'])
    // "Edit trip" leads visually too: the same trip would time out again.
    expect(within(alert).getByRole('button', { name: 'Edit trip' })).toHaveClass(
      'MuiButton-contained',
    )
    expect(within(alert).getByRole('button', { name: 'Try again' })).toHaveClass(
      'MuiButton-outlined',
    )

    await user.click(within(alert).getByRole('button', { name: 'Edit trip' }))
    expect(onEditTrip).toHaveBeenCalledWith(null)

    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    expect(api.requests(PLAN)).toHaveLength(2)
  })

  it.each([
    ['routing_timeout', 1, 504, 'The routes took too long to work out'],
    ['provider_unavailable', 2, 503, 'Route or weather service unavailable'],
  ])(
    'shows %s after %i plan request(s): a router timeout is not retried, an outage is retried once',
    async (code, posts, status, title) => {
      const api = stubApi({ [PLAN]: () => apiErrorResponse(status, code) })
      // The app's own retry policy, without the wait between attempts.
      const queryClient = new QueryClient({
        defaultOptions: { queries: { ...queryDefaults, retryDelay: 0 } },
      })
      renderWithProviders(<Harness />, { queryClient })

      expect(await screen.findByRole('alert')).toHaveTextContent(title)
      await nextTask()
      expect(api.requests(PLAN)).toHaveLength(posts)
    },
  )

  it('explains a network failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    renderWithProviders(<Harness />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent("Can't reach the planner")
    expect(within(alert).getByRole('button', { name: 'Try again' })).toBeVisible()
  })
})
