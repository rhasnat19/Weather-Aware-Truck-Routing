import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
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
  formatWeekdayTime,
} from '../../../utils/format'
import { riskSummary } from '../utils/routeSummary'
import { RouteList } from './RouteList'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']

const PLANS = [
  ['planRecommended', planRecommended],
  ['planProvisional', planProvisional],
  ['planNoClearRoute', planNoClearRoute],
  ['planTwoRoutes', planTwoRoutes],
  ['planSparse', planSparse],
] as const

const BEST_CHIP = {
  recommended: 'Recommended',
  provisional: 'Leads for now',
  no_clear_route: 'Least exposure',
} as const

/** The chip the design gives a route: verdict for rank 1, then No Travel, then the rank. */
function expectedChip(plan: RoutePlan, route: RouteOption): string {
  if (route.id === plan.recommendation.route_id) return BEST_CHIP[plan.recommendation.status]
  if (route.miles_by_level.no_travel > 0) return 'Avoid · No Travel'
  return `${['1st', '2nd', '3rd'][route.rank - 1]} choice`
}

function byRank(plan: RoutePlan): RouteOption[] {
  return plan.routes.toSorted((a, b) => a.rank - b.rank)
}

function renderList(plan: RoutePlan, selectedRouteId = plan.recommendation.route_id) {
  const onSelectRoute = vi.fn()
  const view = renderWithProviders(
    <RouteList plan={plan} selectedRouteId={selectedRouteId} onSelectRoute={onSelectRoute} />,
  )
  return { ...view, onSelectRoute }
}

function cards(): HTMLElement[] {
  return within(screen.getByRole('list')).getAllByRole('button')
}

function cardFor(route: RouteOption): HTMLElement {
  return screen.getByRole('button', { name: new RegExp(`\\bRoute ${route.id}\\b`) })
}

describe('RouteList', () => {
  it('covers every chip in the fixtures', () => {
    const chips = PLANS.flatMap(([, plan]) => plan.routes.map((route) => expectedChip(plan, route)))
    expect(chips).toEqual(
      expect.arrayContaining([
        'Recommended',
        'Leads for now',
        'Least exposure',
        'Avoid · No Travel',
        '2nd choice',
      ]),
    )
  })

  it.each(PLANS)('lists the routes of %s best first, each named by its chip', (_name, plan) => {
    renderList(plan)

    const names = byRank(plan).map((route) =>
      [expectedChip(plan, route), `Route ${route.id}`, route.name].filter(Boolean).join(' '),
    )
    expect(cards()).toHaveLength(names.length)
    cards().forEach((card, index) => expect(card).toHaveAccessibleName(names[index]))
  })

  it('calls onSelectRoute with the route that was tapped', async () => {
    const other = byRank(planRecommended).at(-1)
    if (!other || other.id === planRecommended.recommendation.route_id) {
      throw new Error('The fixture needs a second route')
    }
    const { user, onSelectRoute } = renderList(planRecommended)

    await user.click(cardFor(other))

    expect(onSelectRoute).toHaveBeenCalledWith(other.id)
  })

  it('selects a route from the keyboard', async () => {
    const [, second] = byRank(planRecommended)
    if (!second) throw new Error('The fixture needs a second route')
    const { user, onSelectRoute } = renderList(planRecommended)

    await user.tab()
    await user.tab()
    expect(cardFor(second)).toHaveFocus()
    await user.keyboard('{Enter}')

    expect(onSelectRoute).toHaveBeenCalledWith(second.id)
  })

  it('presses the selected card only', () => {
    const selected = byRank(planRecommended).at(-1)
    if (!selected) throw new Error('The fixture needs a route')
    renderList(planRecommended, selected.id)

    for (const route of planRecommended.routes) {
      expect(cardFor(route)).toHaveAttribute('aria-pressed', String(route.id === selected.id))
    }
  })

  it('keeps each card valid as a button, with only inline content inside', () => {
    renderList(planNoClearRoute)

    for (const card of cards()) {
      expect(card).toHaveAttribute('type', 'button')
      expect(card.querySelector('div, p, h1, h2, h3, h4, h5, h6, ul, button')).toBeNull()
    }
  })

  it('shows drive time, the time against the fastest route, distance and arrival', () => {
    const { recommendation } = planRecommended
    const fastest = planRecommended.routes.find(
      (route) => route.id === recommendation.fastest_route_id,
    )
    if (!fastest) throw new Error('The fixture needs its fastest route')
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      const card = cardFor(route)
      const extra = route.travel_time_s - fastest.travel_time_s
      expect(within(card).getByText(formatDuration(route.travel_time_s))).toBeVisible()
      const vsFastest =
        route.id === fastest.id
          ? 'Fastest'
          : Math.round(extra / 60) < 1
            ? '+<1 min'
            : `+${formatDuration(extra)}`
      expect(within(card).getByText(vsFastest)).toBeVisible()
      expect(card).toHaveTextContent(
        `${formatMiles(route.distance_miles, { whole: true })} · arrives ${formatWeekdayTime(route.arrival_time)}`,
      )
    }
  })

  it('breaks the distance and arrival line only between its parts', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      const card = cardFor(route)
      const parts = [
        `${formatMiles(route.distance_miles, { whole: true })} ·`,
        `arrives ${formatWeekdayTime(route.arrival_time)}`,
      ]
      for (const part of parts) {
        expect(within(card).getByText(part)).toHaveStyle({ whiteSpace: 'nowrap' })
      }
    }
  })

  it('describes each card with its miles in risky weather and its risk strip', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      const miles = route.miles_by_level
      expect(cardFor(route)).toHaveAccessibleDescription(
        expect.stringContaining(
          `${riskSummary(miles)} Miles in risky weather Severe ${formatMiles(miles.severe)} High ${formatMiles(miles.high)} No Travel ${formatMiles(miles.no_travel)}`,
        ),
      )
    }
  })

  it('describes the average risk as its own block, after the miles in risky weather', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      const blocks = (cardFor(route).getAttribute('aria-describedby') ?? '')
        .split(' ')
        .map((id) => document.getElementById(id))
      const risky = blocks.findIndex((block) =>
        block?.textContent?.startsWith('Miles in risky weather'),
      )
      const average = blocks.findIndex((block) => block?.textContent?.includes('Average risk'))
      expect(risky).toBeGreaterThanOrEqual(0)
      expect(average).toBe(risky + 1)
      expect(blocks[risky]).not.toHaveTextContent('Average risk')
    }
  })

  it('shows every route’s average risk on its 0–4 scale, and says the scale in words', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      if (route.average_risk === null) throw new Error('The fixture routes need an average risk')
      const value = formatAverageRisk(route.average_risk)
      const card = cardFor(route)
      expect(card).toHaveAccessibleDescription(
        expect.stringContaining(
          `No Travel ${formatMiles(route.miles_by_level.no_travel)} Average risk ${value} on a scale of 0 to 4.`,
        ),
      )
      expect(card).not.toHaveAccessibleDescription(expect.stringContaining('(0–4)'))
      expect(within(card).getByText('Average risk (0–4)')).toBeVisible()
      expect(within(card).getByText(value)).toBeVisible()
    }
  })

  it('shows a dash for the average risk of a route with no forecast at all', () => {
    const [first, ...rest] = planRecommended.routes
    if (!first) throw new Error('The fixture needs a route')
    const plan: RoutePlan = {
      ...planRecommended,
      routes: [{ ...first, average_risk: null }, ...rest],
    }
    renderList(plan)

    expect(within(cardFor(first)).getByText('–')).toBeVisible()
    expect(cardFor(first)).toHaveAccessibleDescription(
      expect.stringContaining('Average risk unknown: this route has no forecast.'),
    )
  })

  it('mutes an average risk of 0.00 like a zero mile count', () => {
    const [first, second, ...rest] = planRecommended.routes
    if (!first || !second || second.average_risk === null) {
      throw new Error('The fixture needs two routes, the second with an average risk')
    }
    const quiet = { ...first, average_risk: 0.004 }
    const plan: RoutePlan = { ...planRecommended, routes: [quiet, second, ...rest] }
    renderList(plan)

    const zeroRisk = within(cardFor(quiet)).getByText(formatAverageRisk(0))
    const zeroMiles = within(cardFor(quiet)).getAllByText(formatMiles(0))[0]
    if (!zeroMiles) throw new Error('The fixture route needs a zero mile count')
    const shown = within(cardFor(second)).getByText(formatAverageRisk(second.average_risk))
    expect(getComputedStyle(zeroRisk).color).not.toBe('')
    expect(getComputedStyle(zeroRisk).color).toBe(getComputedStyle(zeroMiles).color)
    expect(getComputedStyle(shown).color).not.toBe(getComputedStyle(zeroRisk).color)
  })

  it('notes how many miles of a route have no forecast yet', () => {
    const blind = planProvisional.routes.filter((route) => route.miles_by_level.unknown > 0)
    expect(blind.length).toBeGreaterThan(0)
    renderList(planProvisional)

    for (const route of blind) {
      expect(cardFor(route)).toHaveTextContent(
        `No forecast yet for ${formatMiles(route.miles_by_level.unknown)} of this route`,
      )
    }
  })

  it('leaves the no-forecast note out when every mile has a forecast', () => {
    expect(planRecommended.routes.every((route) => route.miles_by_level.unknown === 0)).toBe(true)
    renderList(planRecommended)

    expect(screen.queryByText(/No forecast yet/)).not.toBeInTheDocument()
  })

  it('names an unnamed route by its letter', () => {
    const [route] = planSparse.routes
    expect(route?.name).toBeNull()
    if (!route) throw new Error('The fixture needs a route')
    renderList(planSparse)

    expect(within(cardFor(route)).getAllByText(`Route ${route.id}`)).toHaveLength(2)
  })

  it.each([
    [planTwoRoutes, 'Only two truck routes were found for this trip.'],
    [planSparse, 'Only one truck route was found for this trip.'],
  ])('says when fewer than three routes came back (%#)', (plan, note) => {
    renderList(plan)

    expect(screen.getByText(note)).toBeVisible()
  })

  it('adds no note when three routes came back', () => {
    expect(planRecommended.routes).toHaveLength(3)
    renderList(planRecommended)

    expect(screen.queryByText(/truck routes? (was|were) found/)).not.toBeInTheDocument()
  })
})
