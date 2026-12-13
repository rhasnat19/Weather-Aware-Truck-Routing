import { useEffect } from 'react'
import { act, fireEvent, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { components } from '../../../api/schema'
import { planProvisional } from '../../../test/fixtures/planProvisional'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { stubApi } from '../../../test/fetchStub'
import { renderWithProviders } from '../../../test/renderWithProviders'
import { formatDateTime, formatLoad } from '../../../utils/format'
import { toLocalInputValue } from '../../../utils/localInputValue'
import type { RouteMapSlotProps } from '../../../utils/mapSlot'
import { riskDisplay } from '../../../utils/riskDisplay'
import {
  NO_FORECAST_THIS_HOUR,
  PLAY_STEP_MS,
  hourInstant,
  hourValueText,
  truckHeadline,
} from '../utils/forecastHour'
import { shortPlaceLabel } from '../../../utils/placeLabels'
import { ForecastPanel } from './ForecastPanel'

type RoutePlan = components['schemas']['RoutePlan']

const DESTINATION = 'St. Louis, MO, United States'

const slot = { mounts: 0, last: null as RouteMapSlotProps | null }

// Stands in for the lazy map: counts mounts and shows what the panel passes it.
function MapProbe(props: RouteMapSlotProps) {
  useEffect(() => {
    slot.mounts += 1
  }, [])
  useEffect(() => {
    slot.last = props
  })
  const other = props.plan.routes.find((route) => route.id !== props.selectedRouteId)
  return (
    <div>
      <p>{`Map hour ${props.hour}, ${props.expanded ? 'in the panel' : 'in place'}`}</p>
      {other && (
        <button type="button" onClick={() => props.onSelectRoute(other.id)}>
          {`Map: Route ${other.id}`}
        </button>
      )}
    </div>
  )
}

function renderPanel(
  plan: RoutePlan = planRecommended,
  { onSelectRoute = vi.fn() }: { onSelectRoute?: (id: string) => void } = {},
) {
  const ui = (current: RoutePlan) => (
    <ForecastPanel
      plan={current}
      selectedRouteId={current.recommendation.route_id}
      onSelectRoute={onSelectRoute}
      destinationLabel={DESTINATION}
      renderMap={(props) => <MapProbe {...props} />}
    />
  )
  const view = renderWithProviders(ui(plan))
  return { ...view, rerenderWith: (next: RoutePlan) => view.rerender(ui(next)) }
}

function selectedRoute(plan: RoutePlan) {
  const route = plan.routes.find((option) => option.id === plan.recommendation.route_id)
  if (!route) throw new Error('The fixture’s recommended route is missing')
  return route
}

const slider = () => screen.getByRole('slider', { name: 'Forecast hour' })
const mapRegion = () => screen.getByRole('region', { name: 'Route map' })
const playButton = () => screen.getByRole('button', { name: /^Play the forecast/ })
const replayButton = () =>
  screen.getByRole('button', { name: 'Replay the forecast from departure' })

function jumpTo(plan: RoutePlan, hour: number) {
  fireEvent.change(screen.getByLabelText('Or jump to a time'), {
    target: { value: toLocalInputValue(hourInstant(plan.departure_time, hour)) },
  })
}

describe('ForecastPanel', () => {
  beforeEach(() => {
    slot.mounts = 0
    slot.last = null
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('moves the hour from the keyboard and passes it straight to the map', async () => {
    const { user } = renderPanel()
    expect(slider()).toHaveAttribute(
      'aria-valuetext',
      hourValueText(planRecommended.departure_time, 0),
    )

    slider().focus()
    await user.keyboard('{ArrowRight}{ArrowRight}')

    expect(slider()).toHaveValue('2')
    expect(slider()).toHaveAttribute(
      'aria-valuetext',
      hourValueText(planRecommended.departure_time, 2),
    )
    expect(screen.getByText('Map hour 2, in place')).toBeInTheDocument()
    const label = `Forecast hour: ${formatDateTime(hourInstant(planRecommended.departure_time, 2))} (+2 h)`
    expect(
      screen.getByText(
        (_, element) => element?.tagName === 'LABEL' && element.textContent === label,
      ),
    ).toBeInTheDocument()
    // "(+2 h)" never breaks across lines.
    expect(screen.getByText('(+2 h)')).toHaveStyle({ whiteSpace: 'nowrap' })
  })

  it('shows no value bubble over the "Forecast hour" line while the slider is in use', async () => {
    const { user } = renderPanel()

    slider().focus()
    await user.keyboard('{ArrowRight}')

    expect(document.querySelector('.MuiSlider-valueLabel')).toBeNull()
    expect(slider()).toHaveAttribute(
      'aria-valuetext',
      hourValueText(planRecommended.departure_time, 1),
    )
  })

  it('makes no request while the hour changes', async () => {
    const api = stubApi({})
    const { user } = renderPanel()

    slider().focus()
    await user.keyboard('{ArrowRight}{PageUp}{End}{Home}')

    expect(api.fetchMock).not.toHaveBeenCalled()
  })

  it('plays one hour every 450 ms and stops at +48 h', async () => {
    // Only the playback interval is faked; user-event and React keep their real timers.
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const { user } = renderPanel()

    await user.click(playButton())
    act(() => vi.advanceTimersByTime(PLAY_STEP_MS))
    expect(slider()).toHaveValue('1')
    expect(screen.getByRole('button', { name: 'Pause the forecast animation' })).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(PLAY_STEP_MS * 60))

    expect(slider()).toHaveValue('48')
    expect(replayButton()).toBeInTheDocument()
  })

  it('names Play as a replay at +48 h, and starts again from departure when pressed', async () => {
    // Only the playback interval is faked; user-event and React keep their real timers.
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const { user } = renderPanel()
    slider().focus()
    await user.keyboard('{End}')
    expect(screen.queryByRole('button', { name: /^Play the forecast/ })).not.toBeInTheDocument()

    await user.click(replayButton())

    expect(slider()).toHaveValue('0')
    act(() => vi.advanceTimersByTime(PLAY_STEP_MS))
    expect(slider()).toHaveValue('1')
  })

  it('stops playing when the driver moves the slider', async () => {
    // Only the playback interval is faked; user-event and React keep their real timers.
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const { user } = renderPanel()
    await user.click(playButton())
    act(() => vi.advanceTimersByTime(PLAY_STEP_MS * 3))

    slider().focus()
    await user.keyboard('{ArrowRight}')
    act(() => vi.advanceTimersByTime(PLAY_STEP_MS * 5))

    expect(slider()).toHaveValue('4')
    expect(playButton()).toBeInTheDocument()
  })

  it('steps an hour at a time and goes no earlier than departure', async () => {
    const { user } = renderPanel()

    await user.click(screen.getByRole('button', { name: 'One hour later' }))
    expect(slider()).toHaveValue('1')
    await user.click(screen.getByRole('button', { name: 'One hour earlier' }))
    await user.click(screen.getByRole('button', { name: 'One hour earlier' }))

    expect(slider()).toHaveValue('0')
    expect(screen.getByRole('button', { name: 'One hour earlier' })).toHaveAttribute(
      'aria-disabled',
      'true',
    )
  })

  it('jumps to the hour picked in the time field', () => {
    renderPanel()

    jumpTo(planRecommended, 7)

    expect(slider()).toHaveValue('7')
    expect(screen.getByText('+7 h after departure')).toBeInTheDocument()
  })

  it('shows the truck’s conditions for the hour as the API sends them', () => {
    const route = selectedRoute(planRecommended)
    const at = route.hourly[0]
    if (!at?.weather) throw new Error('The fixture should have weather at departure')
    renderPanel()

    const card = screen.getByRole('region', { name: 'Conditions at a time' })
    expect(within(card).getByText(truckHeadline(at, route.id))).toBeInTheDocument()
    expect(within(card).getByText(riskDisplay(at.risk_level).label)).toBeInTheDocument()
    expect(within(card).getByText(at.reason)).toBeInTheDocument()
    expect(within(card).getByText(/^Nearest checkpoint: mile/)).toBeInTheDocument()
  })

  it('says the trip is complete once the truck has arrived', () => {
    const route = selectedRoute(planRecommended)
    const arrivedAt = route.hourly.findIndex((hour) => hour.arrived)
    expect(arrivedAt).toBeGreaterThan(0)
    renderPanel()

    jumpTo(planRecommended, arrivedAt)

    const card = screen.getByRole('region', { name: 'Conditions at a time' })
    expect(within(card).getByText(`Route ${route.id} · trip complete`)).toBeInTheDocument()
    expect(within(card).getByText(`Arrived in ${shortPlaceLabel(DESTINATION)}`)).toBeInTheDocument()
  })

  it('shows the no-forecast pill over the map from the first hour without a forecast', () => {
    const plan = planProvisional
    const firstMissing = plan.heatmap.available_hours
    expect(firstMissing).toBeLessThan(49)
    renderPanel(plan)
    expect(within(mapRegion()).queryByText(NO_FORECAST_THIS_HOUR)).not.toBeInTheDocument()

    jumpTo(plan, firstMissing)

    expect(within(mapRegion()).getByText(NO_FORECAST_THIS_HOUR)).toBeInTheDocument()
  })

  it('shows the no-forecast pill from departure when no cell forecast could be fetched', () => {
    const plan: RoutePlan = {
      ...planRecommended,
      heatmap: {
        ...planRecommended.heatmap,
        available_hours: 0,
        cells: planRecommended.heatmap.cells.map((cell) => ({
          ...cell,
          levels: cell.levels.map(() => null),
        })),
      },
    }
    renderPanel(plan)

    expect(within(mapRegion()).getByText(NO_FORECAST_THIS_HOUR)).toBeInTheDocument()
  })

  it.each(['Forecast unavailable', 'No forecast published for this hour'])(
    'shows the API’s reason "%s" in the card and the summary when the truck’s hour has no forecast',
    async (reason) => {
      const hour = 1
      const routeId = planRecommended.recommendation.route_id
      const plan: RoutePlan = {
        ...planRecommended,
        routes: planRecommended.routes.map((route) =>
          route.id !== routeId
            ? route
            : {
                ...route,
                hourly: route.hourly.map((at, index) =>
                  index === hour ? { ...at, weather: null, risk_level: null, reason } : at,
                ),
              },
        ),
      }
      const { user } = renderPanel(plan)

      jumpTo(plan, hour)

      const card = screen.getByRole('region', { name: 'Conditions at a time' })
      expect(within(card).getByText(reason)).toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: 'Expand map to a side panel' }))
      // The one-line summary keeps where the truck is, then the reason.
      expect(
        within(screen.getByRole('dialog', { name: 'Route map' })).getByText(
          new RegExp(`^Truck at mile .+ · ${reason}$`),
        ),
      ).toBeInTheDocument()
    },
  )

  it('starts again at departure, paused, when a new plan arrives', async () => {
    const { user, rerenderWith } = renderPanel()
    slider().focus()
    await user.keyboard('{End}')

    rerenderWith(planProvisional)

    expect(slider()).toHaveValue('0')
    expect(slot.mounts).toBe(1)
  })

  it('starts at departure, paused, when an earlier plan comes back from the cache', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    const { user, rerenderWith } = renderPanel()
    slider().focus()
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}')
    await user.click(playButton())

    rerenderWith(planProvisional)
    rerenderWith(planRecommended)
    act(() => vi.advanceTimersByTime(PLAY_STEP_MS * 4))

    expect(slider()).toHaveValue('0')
    expect(playButton()).toBeInTheDocument()
  })

  it('passes a route picked on the map up to the planner', async () => {
    const onSelectRoute = vi.fn()
    const { user } = renderPanel(planRecommended, { onSelectRoute })
    const other = planRecommended.routes.find(
      (route) => route.id !== planRecommended.recommendation.route_id,
    )

    await user.click(screen.getByRole('button', { name: `Map: Route ${other?.id}` }))

    expect(onSelectRoute).toHaveBeenCalledWith(other?.id)
  })

  it('moves the same map into the side panel and back, without remounting it', async () => {
    const { user } = renderPanel()

    await user.click(screen.getByRole('button', { name: 'Expand map to a side panel' }))

    expect(screen.getByText('The map is open in the side panel')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus()
    expect(slot.last?.expanded).toBe(true)
    expect(
      within(screen.getByRole('dialog', { name: 'Route map' })).getByRole('list', {
        name: 'Risk levels',
      }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Bring it back here' }))

    expect(screen.queryByText('The map is open in the side panel')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Expand map to a side panel' })).toHaveFocus()
    expect(slot.last?.expanded).toBe(false)
    expect(slot.mounts).toBe(1)
  })

  it('opens the side panel as a modal dialog and puts the page behind it out of reach', async () => {
    const { user } = renderPanel()

    await user.click(screen.getByRole('button', { name: 'Expand map to a side panel' }))

    const dialog = screen.getByRole('dialog', { name: 'Route map' })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    expect(dialog.closest('[inert]')).toBeNull()
    expect(
      screen.getByRole('region', { name: 'Conditions at a time' }).closest('[inert]'),
    ).not.toBeNull()

    await user.click(screen.getByRole('button', { name: 'Close' }))

    expect(document.querySelector('[inert]')).toBeNull()
    expect(screen.getByRole('region', { name: 'Route map' })).toBeInTheDocument()
  })

  it('keeps Tab and Shift+Tab inside the open side panel', async () => {
    const { user } = renderPanel()
    await user.click(screen.getByRole('button', { name: 'Expand map to a side panel' }))
    const dialog = screen.getByRole('dialog', { name: 'Route map' })

    for (let step = 0; step < 8; step += 1) {
      await user.tab()
      expect(dialog.contains(document.activeElement)).toBe(true)
    }
    for (let step = 0; step < 8; step += 1) {
      await user.tab({ shift: true })
      expect(dialog.contains(document.activeElement)).toBe(true)
    }
  })

  it('never lets the map frame shrink inside the panel', async () => {
    const { user } = renderPanel()
    await user.click(screen.getByRole('button', { name: 'Expand map to a side panel' }))

    // jsdom has no layout, so this pins the cause: the frame is the one item that would give way.
    const frame = screen.getByText(/^Map hour/).parentElement?.parentElement
    if (!frame) throw new Error('No map frame')
    expect(getComputedStyle(frame).flexShrink).toBe('0')
  })

  it('closes the side panel with Escape', async () => {
    const { user } = renderPanel()
    await user.click(screen.getByRole('button', { name: 'Expand map to a side panel' }))

    await user.keyboard('{Escape}')

    expect(screen.getByRole('button', { name: 'Expand map to a side panel' })).toHaveFocus()
    expect(slot.mounts).toBe(1)
  })

  it('explains the shading for the planned load and credits the data sources', () => {
    renderPanel()

    expect(
      screen.getByText(
        `Shaded cells are the forecast at the hour shown, judged for a ${formatLoad(planRecommended.load_weight_lb)} lb load. Low is left clear; grey means no forecast.`,
      ),
    ).toBeInTheDocument()
    for (const attribution of planRecommended.attributions) {
      const link = screen.getByRole('link', {
        name: new RegExp(attribution.label.replace(/[()]/g, '\\$&')),
      })
      expect(link).toHaveAttribute('href', attribution.url)
      expect(link).toHaveAttribute('rel', 'noopener noreferrer')
      expect(link).toHaveAttribute('target', '_blank')
    }
  })
})
