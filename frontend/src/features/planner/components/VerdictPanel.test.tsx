import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { components } from '../../../api/schema'
import { planNoClearRoute } from '../../../test/fixtures/planNoClearRoute'
import { planProvisional } from '../../../test/fixtures/planProvisional'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { planSparse } from '../../../test/fixtures/planSparse'
import { planTwoRoutes } from '../../../test/fixtures/planTwoRoutes'
import { renderWithProviders } from '../../../test/renderWithProviders'
import {
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatTime,
  formatWeekday,
} from '../../../utils/format'
import { RouteList } from './RouteList'
import { VerdictPanel } from './VerdictPanel'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']
type Recommendation = components['schemas']['Recommendation']
type DecidedBy = components['schemas']['DecidedBy']

const miles = (value: number) => formatMiles(value)

/** The design's wording and format for each ranking criterion. */
const CRITERIA: Record<
  DecidedBy,
  { label: string; inSentence: string; format: (value: number) => string }
> = {
  no_travel_miles: { label: 'No Travel miles', inSentence: 'No Travel miles', format: miles },
  severe_miles: { label: 'Severe miles', inSentence: 'severe miles', format: miles },
  high_miles: { label: 'High miles', inSentence: 'high miles', format: miles },
  average_risk: { label: 'Average risk', inSentence: 'average risk', format: formatAverageRisk },
  travel_time: { label: 'Travel time', inSentence: 'travel time', format: formatDuration },
  provider_order: {
    label: 'Provider order',
    inSentence: 'provider order',
    format: (value) => `option ${value}`,
  },
}

function recommendedRoute(plan: RoutePlan): RouteOption {
  const route = plan.routes.find((option) => option.id === plan.recommendation.route_id)
  if (!route) throw new Error('The fixture has no recommended route')
  return route
}

function routeById(plan: RoutePlan, id: string | null): RouteOption {
  const route = plan.routes.find((option) => option.id === id)
  if (!route) throw new Error(`The fixture has no route ${String(id)}`)
  return route
}

/** The fixture's comparison, worded and formatted as the design asks. */
function comparison(rec: Recommendation) {
  const { decided_by: decidedBy, winner_value: winner, runner_up_value: runnerUp } = rec
  if (decidedBy === null || winner === null || runnerUp === null || !rec.runner_up_route_id) {
    throw new Error('The fixture needs a comparison between two routes')
  }
  const criterion = CRITERIA[decidedBy]
  return {
    label: criterion.label,
    winner: criterion.format(winner),
    runnerUp: criterion.format(runnerUp),
    runnerUpId: rec.runner_up_route_id,
    sentence: `Chosen on ${criterion.inSentence}: ${criterion.format(winner)} against ${criterion.format(runnerUp)} on Route ${rec.runner_up_route_id}.`,
  }
}

/** The design's drive-time sentence; under half a minute behind is "about the same", never "0 min". */
function timeSentence(rec: Recommendation): string {
  const fastest = `Route ${rec.fastest_route_id}, the fastest`
  if (rec.route_id === rec.fastest_route_id) return 'It is also the fastest option.'
  if (Math.round(rec.extra_travel_time_s / 60) < 1) {
    return `It has about the same drive time as ${fastest}.`
  }
  return `It takes ${formatDuration(rec.extra_travel_time_s)} longer than ${fastest}.`
}

/** The design's closing sentence for Severe and High miles the named route still crosses; '' for none. */
function stillCrosses(route: RouteOption): string {
  const { severe, high } = route.miles_by_level
  const crossed = [
    severe > 0 ? `${formatMiles(severe)} of Severe` : null,
    high > 0 ? `${formatMiles(high)} of High` : null,
  ].filter((part) => part !== null)
  return crossed.length === 0 ? '' : ` It still crosses ${crossed.join(' and ')} weather.`
}

function withExtraTime(plan: RoutePlan, extraSeconds: number): RoutePlan {
  const rec = plan.recommendation
  const fastest =
    extraSeconds > 0
      ? (plan.routes.find((route) => route.id !== rec.route_id)?.id ?? rec.fastest_route_id)
      : rec.route_id
  return {
    ...plan,
    recommendation: { ...rec, extra_travel_time_s: extraSeconds, fastest_route_id: fastest },
  }
}

function renderVerdict(plan: RoutePlan, driverName = 'Jordan Rivera') {
  return renderWithProviders(<VerdictPanel plan={plan} driverName={driverName} />)
}

function region() {
  return screen.getByRole('region')
}

/** The chip around a status label: the label text sits in the chip's own element. */
function badge(label: string): HTMLElement {
  const chip = screen.getByText(label).parentElement
  if (!chip) throw new Error(`No chip holds "${label}"`)
  return chip
}

/** The decorative ring that sweeps out once when a verdict arrives. */
function highlight(): HTMLElement {
  return within(region()).getByTestId('verdict-highlight')
}

function withRecommendation(plan: RoutePlan, change: Partial<Recommendation>): RoutePlan {
  return { ...plan, recommendation: { ...plan.recommendation, ...change } }
}

describe('VerdictPanel', () => {
  it('names the recommended route and explains the deciding criterion and the drive time', () => {
    const rec = planRecommended.recommendation
    expect(rec.status).toBe('recommended')
    renderVerdict(planRecommended)

    expect(screen.getByText('Recommended route')).toBeVisible()
    expect(
      screen.getByRole('heading', { level: 1, name: `Take Route ${rec.route_id}, Jordan.` }),
    ).toBeVisible()
    expect(
      screen.getByText(
        `${comparison(rec).sentence} ${timeSentence(rec)}${stillCrosses(recommendedRoute(planRecommended))}`,
      ),
    ).toBeVisible()
  })

  it.each([
    ['takes longer than the fastest route', 780],
    ['is also the fastest route', 0],
  ])('says so when the recommended route %s', (_case, extraSeconds) => {
    const plan = withExtraTime(planRecommended, extraSeconds)
    renderVerdict(plan)

    expect(
      screen.getByText(
        `${comparison(plan.recommendation).sentence} ${timeSentence(plan.recommendation)}${stillCrosses(recommendedRoute(plan))}`,
      ),
    ).toBeVisible()
  })

  it('marks a provisional recommendation and says how much of the route has no forecast', () => {
    const rec = planProvisional.recommendation
    expect(rec.status).toBe('provisional')
    const unknown = recommendedRoute(planProvisional).miles_by_level.unknown
    renderVerdict(planProvisional)

    expect(screen.getByText('Provisional recommendation')).toBeVisible()
    expect(
      screen.getByRole('heading', {
        level: 1,
        name: `Route ${rec.route_id} leads for now, Jordan.`,
      }),
    ).toBeVisible()
    expect(
      screen.getByText(
        `${formatMiles(unknown)} of this route has no forecast yet, so the ranking covers only the forecast part. ` +
          `${comparison(rec).sentence} ${timeSentence(rec)}${stillCrosses(recommendedRoute(planProvisional))} Plan again closer to departure.`,
      ),
    ).toBeVisible()
  })

  it('warns when every route crosses No Travel weather, naming the one with the least', () => {
    const rec = planNoClearRoute.recommendation
    expect(rec.status).toBe('no_clear_route')
    const noTravel = recommendedRoute(planNoClearRoute).miles_by_level.no_travel
    renderVerdict(planNoClearRoute)

    expect(screen.getByText('Weather warning')).toBeVisible()
    expect(
      screen.getByRole('heading', { level: 1, name: 'Hold on, Jordan. No route is clear.' }),
    ).toBeVisible()
    expect(
      screen.getByText(
        `Every route crosses No Travel weather at this departure time. Route ${rec.route_id} has the least (${formatMiles(noTravel)}). A later departure may clear it.`,
      ),
    ).toBeVisible()
  })

  it('leaves the greeting out when the driver gave no name', () => {
    renderVerdict(planRecommended, '')

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: `Take Route ${planRecommended.recommendation.route_id}.`,
      }),
    ).toBeVisible()
  })

  it('leaves the name out of the warning too', () => {
    renderVerdict(planNoClearRoute, '  ')

    expect(
      screen.getByRole('heading', { level: 1, name: 'Hold on. No route is clear.' }),
    ).toBeVisible()
  })

  it('shows the deciding criterion, the extra drive time and the arrival as figure cards', () => {
    const plan = withExtraTime(planRecommended, 780)
    const rec = plan.recommendation
    const route = recommendedRoute(plan)
    const { label, winner, runnerUp, runnerUpId } = comparison(rec)
    renderVerdict(plan)

    const cards = within(region()).getAllByRole('group')
    expect(cards.map((card) => card.textContent)).toEqual([
      `${label}${winner}Route ${runnerUpId}: ${runnerUp}`,
      `Extra drive time+${formatDuration(rec.extra_travel_time_s)}vs Route ${rec.fastest_route_id}, the fastest`,
      `Arrives${formatTime(route.arrival_time)}${formatWeekday(route.arrival_time)} · ${formatMiles(route.distance_miles, { whole: true })} · ${formatDuration(route.travel_time_s)}`,
    ])
    expect(screen.getByRole('group', { name: label })).toBeVisible()
  })

  it('says there is no extra drive time when the route is also the fastest', () => {
    renderVerdict(withExtraTime(planRecommended, 0))

    expect(screen.getByRole('group', { name: 'Extra drive time' })).toHaveTextContent(
      'Extra drive timeNoneAlso the fastest route',
    )
  })

  it('says a single route is the only one found, with no comparison card', () => {
    expect(planSparse.routes).toHaveLength(1)
    expect(planSparse.recommendation.decided_by).toBeNull()
    renderVerdict(planSparse)

    expect(screen.getByText('It is the only truck route found for this trip.')).toBeVisible()
    expect(screen.queryByText(/Chosen on/)).not.toBeInTheDocument()
    expect(
      within(region())
        .getAllByRole('group')
        .map((card) => card.firstChild?.textContent),
    ).toEqual(['Extra drive time', 'Arrives'])
    expect(screen.getByRole('group', { name: 'Extra drive time' })).toHaveTextContent(
      'NoneThe only route found',
    )
  })

  it('words a provisional single route without a ranking', () => {
    const unknown = recommendedRoute(planProvisional).miles_by_level.unknown
    const plan: RoutePlan = {
      ...planSparse,
      recommendation: { ...planSparse.recommendation, status: 'provisional' },
      routes: planSparse.routes.map((route) => ({
        ...route,
        miles_by_level: { ...route.miles_by_level, unknown },
      })),
    }
    renderVerdict(plan)

    expect(
      screen.getByText(
        `${formatMiles(unknown)} of this route has no forecast yet. It is the only truck route found for this trip. Plan again closer to departure.`,
      ),
    ).toBeVisible()
  })

  it('words a single route with No Travel weather without comparing it', () => {
    const noTravel = recommendedRoute(planNoClearRoute).miles_by_level.no_travel
    const plan: RoutePlan = {
      ...planSparse,
      recommendation: { ...planSparse.recommendation, status: 'no_clear_route' },
      routes: planSparse.routes.map((route) => ({
        ...route,
        miles_by_level: { ...route.miles_by_level, no_travel: noTravel },
      })),
    }
    renderVerdict(plan)

    expect(
      screen.getByText(
        `The only truck route found crosses No Travel weather at this departure time (${formatMiles(noTravel)}). A later departure may clear it.`,
      ),
    ).toBeVisible()
  })

  it.each<[DecidedBy, (route: RouteOption) => number]>([
    ['no_travel_miles', (route) => route.miles_by_level.no_travel],
    ['severe_miles', (route) => route.miles_by_level.severe],
    ['high_miles', (route) => route.miles_by_level.high],
    ['average_risk', (route) => route.average_risk ?? 0],
    ['travel_time', (route) => route.travel_time_s],
    ['provider_order', (route) => planRecommended.routes.indexOf(route) + 1],
  ])('words and formats the values when %s decided it', (decidedBy, valueOf) => {
    const rec = planRecommended.recommendation
    const winnerRoute = recommendedRoute(planRecommended)
    const runnerUpRoute = routeById(planRecommended, rec.runner_up_route_id)
    const plan: RoutePlan = {
      ...planRecommended,
      recommendation: {
        ...rec,
        decided_by: decidedBy,
        winner_value: valueOf(winnerRoute),
        runner_up_value: valueOf(runnerUpRoute),
      },
    }
    const { label, winner, runnerUp, runnerUpId, sentence } = comparison(plan.recommendation)
    renderVerdict(plan)

    expect(
      screen.getByText(`${sentence} ${timeSentence(rec)}${stillCrosses(winnerRoute)}`),
    ).toBeVisible()
    expect(screen.getByRole('group', { name: label })).toHaveTextContent(
      `${label}${winner}Route ${runnerUpId}: ${runnerUp}`,
    )
  })

  it('breaks the figure lines only between their parts, never inside a value', () => {
    const rec = planRecommended.recommendation
    const route = recommendedRoute(planRecommended)
    const { label, runnerUp } = comparison(rec)
    renderVerdict(planRecommended)

    const arrives = screen.getByRole('group', { name: 'Arrives' })
    const parts = [
      `${formatWeekday(route.arrival_time)} ·`,
      `${formatMiles(route.distance_miles, { whole: true })} ·`,
      formatDuration(route.travel_time_s),
    ]
    for (const part of parts) {
      expect(within(arrives).getByText(part)).toHaveStyle({ whiteSpace: 'nowrap' })
    }
    const decided = screen.getByRole('group', { name: label })
    expect(within(decided).getByText(runnerUp, { selector: 'span' })).toHaveStyle({
      whiteSpace: 'nowrap',
    })
  })

  it.each([
    [29, '+<1 min'],
    [30, `+${formatDuration(30)}`],
    [31, `+${formatDuration(31)}`],
  ])('agrees with the route card at %i s behind the fastest route', (seconds, label) => {
    const plan = withExtraTime(planRecommended, seconds)
    const rec = plan.recommendation
    renderWithProviders(
      <>
        <VerdictPanel plan={plan} driverName="" />
        <RouteList plan={plan} selectedRouteId={rec.route_id} onSelectRoute={() => {}} />
      </>,
    )

    expect(
      screen.getByText(
        `${comparison(rec).sentence} ${timeSentence(rec)}${stillCrosses(recommendedRoute(plan))}`,
      ),
    ).toBeVisible()
    expect(screen.getByRole('group', { name: 'Extra drive time' })).toHaveTextContent(
      `Extra drive time${label}vs Route ${rec.fastest_route_id}, the fastest`,
    )
    const card = screen.getByRole('button', {
      name: new RegExp(`\\bRoute ${rec.route_id}\\b`),
      pressed: true,
    })
    expect(within(card).getByText(label)).toBeVisible()
    expect(document.body).not.toHaveTextContent(/(^|\D)0 min/)
  })

  it.each([
    ['recommended', planTwoRoutes],
    ['provisional', planProvisional],
  ] as const)(
    'keeps the comparison when the runner-up has no forecast at all (%s)',
    (status, fixture) => {
      const winnerValue = recommendedRoute(fixture).average_risk
      if (winnerValue === null) throw new Error('The fixture route needs an average risk')
      const plan: RoutePlan = {
        ...fixture,
        recommendation: {
          ...fixture.recommendation,
          decided_by: 'average_risk',
          winner_value: winnerValue,
          runner_up_value: null,
        },
      }
      const rec = plan.recommendation
      expect(rec.status).toBe(status)
      expect(plan.routes.length).toBeGreaterThan(1)
      renderVerdict(plan)

      const winner = formatAverageRisk(winnerValue)
      expect(region()).toHaveTextContent(
        `Chosen on average risk: ${winner}. Route ${rec.runner_up_route_id} has no forecast yet.`,
      )
      expect(screen.queryByText(/only truck route/)).not.toBeInTheDocument()
      expect(screen.getByRole('group', { name: 'Average risk' })).toHaveTextContent(
        `Average risk${winner}Route ${rec.runner_up_route_id}: No forecast`,
      )
      if (status === 'provisional') {
        expect(region()).toHaveTextContent('so the ranking covers only the forecast part.')
      }
    },
  )

  it.each([
    ['Severe only', { severe: 25, high: 0 }, 'It still crosses 25 mi of Severe weather.'],
    ['High only', { severe: 0, high: 12 }, 'It still crosses 12 mi of High weather.'],
    [
      'Severe and High',
      { severe: 25, high: 12 },
      'It still crosses 25 mi of Severe and 12 mi of High weather.',
    ],
  ] as const)(
    'says what Severe and High weather the named route still crosses (%s)',
    (_case, miles, sentence) => {
      for (const fixture of [planRecommended, planProvisional]) {
        const routeId = fixture.recommendation.route_id
        const plan: RoutePlan = {
          ...fixture,
          routes: fixture.routes.map((route) =>
            route.id === routeId
              ? { ...route, miles_by_level: { ...route.miles_by_level, ...miles } }
              : route,
          ),
        }
        const { unmount } = renderVerdict(plan)

        const paragraph = screen.getByText(
          (_, element) =>
            element?.tagName === 'P' && (element.textContent ?? '').includes(sentence),
        )
        const text = paragraph.textContent ?? ''
        // After the "Chosen on …" sentences, before the provisional closing line.
        expect(text.indexOf(sentence)).toBeGreaterThan(text.indexOf('Chosen on'))
        expect(text.indexOf('Chosen on')).toBeGreaterThanOrEqual(0)
        if (plan.recommendation.status === 'provisional') {
          expect(text.endsWith(`${sentence} Plan again closer to departure.`)).toBe(true)
        }
        unmount()
      }
    },
  )

  it('adds no such sentence when the named route crosses neither Severe nor High weather', () => {
    const route = recommendedRoute(planTwoRoutes)
    expect(route.miles_by_level.severe + route.miles_by_level.high).toBe(0)
    renderVerdict(planTwoRoutes)

    expect(region()).not.toHaveTextContent('It still crosses')
  })

  it('keeps the No Travel warning as it is, without the Severe and High sentence', () => {
    renderVerdict(planNoClearRoute)

    expect(region()).not.toHaveTextContent('It still crosses')
  })

  it('updates in place when a new plan arrives, leaving the announcement to the planner', () => {
    const { rerender } = renderVerdict(planRecommended)
    const section = region()
    // The planner's own status announces the verdict, so this region must not announce it twice.
    expect(section).not.toHaveAttribute('aria-live')

    rerender(<VerdictPanel plan={planNoClearRoute} driverName="Jordan Rivera" />)

    expect(region()).toBe(section)
    expect(within(section).getByRole('heading', { level: 1 })).toHaveTextContent(
      'Hold on, Jordan. No route is clear.',
    )
  })

  it('labels a recommended verdict with a filled chip and a tick, as on the route card', () => {
    const rec = planRecommended.recommendation
    renderWithProviders(
      <>
        <VerdictPanel plan={planRecommended} driverName="" />
        <RouteList plan={planRecommended} selectedRouteId={rec.route_id} onSelectRoute={() => {}} />
      </>,
    )

    const chip = badge('Recommended route')
    expect(within(chip).getByTestId('badge-check')).toBeInTheDocument()
    expect(within(chip).queryByTestId('badge-warning')).not.toBeInTheDocument()
    expect(chip).toHaveStyle({ borderStyle: 'solid' })
    const cardChip = getComputedStyle(badge('Recommended'))
    const verdictChip = getComputedStyle(chip)
    expect(verdictChip.backgroundColor).not.toBe('')
    expect(verdictChip.backgroundColor).toBe(cardChip.backgroundColor)
    expect(verdictChip.color).toBe(cardChip.color)
  })

  it('labels a provisional verdict with a dashed chip and no tick', () => {
    renderVerdict(planProvisional)

    const chip = badge('Provisional recommendation')
    expect(chip).toHaveStyle({ borderStyle: 'dashed' })
    expect(within(chip).queryByTestId('badge-check')).not.toBeInTheDocument()
    expect(within(chip).queryByTestId('badge-warning')).not.toBeInTheDocument()
    expect(region()).toHaveStyle({ borderStyle: 'dashed' })
  })

  it('labels a weather warning with a chip and the warning icon', () => {
    renderVerdict(planNoClearRoute)

    const chip = badge('Weather warning')
    expect(within(chip).getByTestId('badge-warning')).toBeInTheDocument()
    expect(within(chip).queryByTestId('badge-check')).not.toBeInTheDocument()
    expect(chip).toHaveStyle({ borderStyle: 'solid' })
    expect(region()).toHaveStyle({ borderStyle: 'solid' })
  })

  it.each([
    ['recommended', planRecommended],
    ['provisional', planProvisional],
    ['no clear route', planNoClearRoute],
  ] as const)('keeps the arrival highlight out of the accessibility tree (%s)', (_status, plan) => {
    renderVerdict(plan)

    expect(highlight()).toHaveAttribute('aria-hidden', 'true')
    expect(highlight()).toBeEmptyDOMElement()
  })

  it('replays the highlight when the route, the status or the deciding rule changes, keeping the panel', () => {
    const rec = planRecommended.recommendation
    const changes: RoutePlan[] = [
      withRecommendation(planRecommended, { route_id: 'A', runner_up_route_id: 'B' }),
      withRecommendation(planRecommended, {
        route_id: 'A',
        runner_up_route_id: 'B',
        status: 'provisional',
      }),
      withRecommendation(planRecommended, {
        route_id: 'A',
        runner_up_route_id: 'B',
        status: 'provisional',
        decided_by: 'high_miles',
      }),
    ]
    expect(rec.route_id).not.toBe('A')
    const { rerender } = renderVerdict(planRecommended)
    const section = region()

    for (const plan of changes) {
      const before = highlight()
      rerender(<VerdictPanel plan={plan} driverName="Jordan Rivera" />)

      expect(highlight()).not.toBe(before)
      expect(region()).toBe(section)
    }
  })

  it('updates the comparison card in place when the deciding rule changes, so only the highlight replays', () => {
    const { rerender } = renderVerdict(planRecommended)
    const before = within(region()).getAllByRole('group')

    rerender(
      <VerdictPanel
        plan={withRecommendation(planRecommended, { decided_by: 'high_miles' })}
        driverName="Jordan Rivera"
      />,
    )

    const after = within(region()).getAllByRole('group')
    expect(after[0]).toHaveAccessibleName('High miles')
    after.forEach((card, index) => expect(card).toBe(before[index]))
  })

  it('keeps the highlight as it is when a new plan brings the same recommendation', () => {
    const { rerender } = renderVerdict(planRecommended)
    const before = highlight()

    rerender(
      <VerdictPanel
        plan={{
          ...planRecommended,
          load_weight_lb: 38_000,
          recommendation: { ...planRecommended.recommendation },
        }}
        driverName="Jordan Rivera"
      />,
    )

    expect(highlight()).toBe(before)
  })
})
