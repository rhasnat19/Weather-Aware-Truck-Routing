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
import { riskSummary, riskyMiles } from '../utils/routeSummary'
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

/** The route cards, which are toggle buttons; each card's ⓘ is a plain button beside it. */
function cards(): HTMLElement[] {
  return within(screen.getByRole('list'))
    .getAllByRole('button')
    .filter((button) => button.hasAttribute('aria-pressed'))
}

/** The route's card: the toggle button named for it (its ⓘ is named for it too, but toggles nothing). */
function cardFor(route: RouteOption): HTMLElement {
  const name = new RegExp(`\\bRoute ${route.id}\\b`)
  return (
    screen.queryByRole('button', { name, pressed: true }) ??
    screen.getByRole('button', { name, pressed: false })
  )
}

function infoFor(route: RouteOption): HTMLElement {
  return screen.getByRole('button', { name: `What average risk means for Route ${route.id}` })
}

/** The card's spoken risk-row sentence, for a route that has a forecast. */
function riskSentence(route: RouteOption): string {
  const { summary } = riskyMiles(route.miles_by_level)
  if (summary === null) throw new Error('The fixture route needs a forecast')
  return summary
}

/** The risk pills a card shows, in order. */
function pillsOf(route: RouteOption): (string | null)[] {
  return within(cardFor(route))
    .queryAllByText(/^(Severe|High|No Travel) .+ mi$/)
    .map((pill) => pill.textContent)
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

  it('selects a route from the keyboard, passing each card’s ⓘ on the way', async () => {
    const [first, second] = byRank(planRecommended)
    if (!first || !second) throw new Error('The fixture needs two routes')
    const { user, onSelectRoute } = renderList(planRecommended)

    await user.tab()
    expect(cardFor(first)).toHaveFocus()
    await user.tab()
    expect(infoFor(first)).toHaveFocus()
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

  it('keeps each card valid as a button, with only inline content inside and its ⓘ outside', () => {
    renderList(planNoClearRoute)

    for (const card of cards()) {
      expect(card).toHaveAttribute('type', 'button')
      expect(card.querySelector('div, p, h1, h2, h3, h4, h5, h6, ul, button')).toBeNull()
    }
    for (const route of planNoClearRoute.routes) {
      expect(cardFor(route)).not.toContainElement(infoFor(route))
    }
  })

  it('names each card’s ⓘ for its route', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      const item = cardFor(route).closest('li')
      if (!item) throw new Error('Each card sits in a list item')
      expect(within(item).getByRole('button', { name: /^What average risk means/ })).toBe(
        infoFor(route),
      )
    }
  })

  it('leaves the selection alone when a card’s ⓘ is clicked', async () => {
    const other = byRank(planRecommended).at(-1)
    if (!other || other.id === planRecommended.recommendation.route_id) {
      throw new Error('The fixture needs a second route')
    }
    const { user, onSelectRoute } = renderList(planRecommended)

    await user.click(infoFor(other))

    expect(onSelectRoute).not.toHaveBeenCalled()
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

  it('describes each card with its risk strip, then its miles above Moderate', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      const miles = route.miles_by_level
      expect(cardFor(route)).toHaveAccessibleDescription(
        expect.stringContaining(`${riskSummary(miles)} ${riskSentence(route)}`),
      )
    }
  })

  it('describes a card in the order it reads: strip, no-forecast note, risk row, average risk', () => {
    renderList(planProvisional)

    for (const route of planProvisional.routes) {
      const miles = route.miles_by_level
      if (route.average_risk === null) throw new Error('The fixture routes need an average risk')
      expect(cardFor(route)).toHaveAccessibleDescription(
        expect.stringContaining(
          `${riskSummary(miles)} No forecast yet for ${formatMiles(miles.unknown)} of this route ${riskSentence(route)} Average risk ${formatAverageRisk(route.average_risk)} on a scale`,
        ),
      )
    }
  })

  it('describes the average risk as its own block, right after the miles above Moderate', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      const blocks = (cardFor(route).getAttribute('aria-describedby') ?? '')
        .split(' ')
        .map((id) => document.getElementById(id))
      const risky = blocks.findIndex((block) => block?.textContent === riskSentence(route))
      const average = blocks.findIndex((block) => block?.textContent?.includes('Average risk'))
      expect(risky).toBeGreaterThanOrEqual(0)
      expect(average).toBe(risky + 1)
    }
  })

  it('shows a pill for each level above Moderate a route crosses, Severe then High then No Travel', () => {
    renderList(planNoClearRoute)
    const [first, second, third] = planNoClearRoute.routes
    if (!first || !second || !third) throw new Error('The fixture needs three routes')

    expect(pillsOf(first)).toEqual(['Severe 25 mi', 'No Travel 25 mi'])
    expect(pillsOf(second)).toEqual(['Severe 25 mi', 'High 146.3 mi', 'No Travel 50 mi'])
    expect(pillsOf(third)).toEqual(['Severe 122.1 mi', 'No Travel 125 mi'])
    expect(within(cardFor(first)).queryByText(/^High /)).not.toBeInTheDocument()
  })

  it('says "Nothing above Moderate" for a route with no Severe, High or No Travel miles, and no "0 mi"', () => {
    renderList(planTwoRoutes)

    for (const route of planTwoRoutes.routes) {
      const card = cardFor(route)
      const clear = within(card).getByText('Nothing above Moderate')
      expect(clear).toBeVisible()
      expect(clear.querySelector('svg')).not.toBeNull()
      expect(pillsOf(route)).toEqual([])
      expect(card).not.toHaveTextContent(/(^|\s)0 mi/)
      expect(card).toHaveAccessibleDescription(expect.stringContaining('No miles above Moderate'))
    }
  })

  it('says "in the forecast", without a check mark, when part of a calm route has no forecast yet', () => {
    const [calm] = planProvisional.routes
    if (!calm) throw new Error('The fixture needs a route')
    const { high, severe, no_travel: noTravel, unknown } = calm.miles_by_level
    expect([high, severe, noTravel, unknown > 0]).toEqual([0, 0, 0, true])
    renderList(planProvisional)

    const card = cardFor(calm)
    const line = within(card).getByText('Nothing above Moderate in the forecast')
    expect(line).toBeVisible()
    expect(line.querySelector('svg')).toBeNull()
    expect(within(card).queryByText('Nothing above Moderate')).not.toBeInTheDocument()
    expect(card).toHaveAccessibleDescription(
      expect.stringContaining('No miles above Moderate in the forecast'),
    )
  })

  it('makes no claim about the levels of a route with no forecast at all', () => {
    const [first, ...rest] = planProvisional.routes
    if (!first) throw new Error('The fixture needs a route')
    const blind: RouteOption = {
      ...first,
      average_risk: null,
      miles_by_level: {
        low: 0,
        moderate: 0,
        high: 0,
        severe: 0,
        no_travel: 0,
        unknown: first.distance_miles,
      },
    }
    renderList({ ...planProvisional, routes: [blind, ...rest] })

    const card = cardFor(blind)
    expect(within(card).queryByText(/above Moderate/)).not.toBeInTheDocument()
    expect(pillsOf(blind)).toEqual([])
    expect(card).not.toHaveAccessibleDescription(expect.stringMatching(/above Moderate/))
    expect(card).toHaveTextContent(
      `No forecast yet for ${formatMiles(first.distance_miles)} of this route`,
    )
    expect(within(card).getByText('–')).toBeVisible()
    expect(card).toHaveAccessibleDescription(
      expect.stringContaining('Average risk unknown: this route has no forecast.'),
    )
  })

  it('shows every route’s average risk on its 0–4 scale, and says the scale in words', () => {
    renderList(planRecommended)

    for (const route of planRecommended.routes) {
      if (route.average_risk === null) throw new Error('The fixture routes need an average risk')
      const value = formatAverageRisk(route.average_risk)
      const card = cardFor(route)
      expect(card).toHaveAccessibleDescription(
        expect.stringContaining(
          `${riskSentence(route)} Average risk ${value} on a scale of 0, Low, to 4, No Travel.`,
        ),
      )
      expect(card).not.toHaveAccessibleDescription(expect.stringContaining('(0–4)'))
      expect(within(card).getByText('Avg risk')).toBeVisible()
      expect(within(card).getByText(value)).toBeVisible()
      expect(infoFor(route)).toBeVisible()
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

  it('mutes an average risk of 0.00 like the "Nothing above Moderate" line', () => {
    const [first, second, ...rest] = planRecommended.routes
    if (!first || !second || second.average_risk === null) {
      throw new Error('The fixture needs two routes, the second with an average risk')
    }
    const quiet = {
      ...first,
      average_risk: 0.004,
      miles_by_level: { ...first.miles_by_level, high: 0, severe: 0, no_travel: 0 },
    }
    const plan: RoutePlan = { ...planRecommended, routes: [quiet, second, ...rest] }
    renderList(plan)

    const zeroRisk = within(cardFor(quiet)).getByText(formatAverageRisk(0))
    const clear = within(cardFor(quiet)).getByText('Nothing above Moderate')
    const shown = within(cardFor(second)).getByText(formatAverageRisk(second.average_risk))
    expect(getComputedStyle(zeroRisk).color).not.toBe('')
    expect(getComputedStyle(zeroRisk).color).toBe(getComputedStyle(clear).color)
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

  it('keeps the risk and average-risk row last on every card, so its ⓘ sits beside it', () => {
    renderList(planProvisional)

    for (const card of cards()) {
      expect(card.lastElementChild).toHaveTextContent(/Avg risk/)
      expect(card.lastElementChild).not.toHaveTextContent(/No forecast yet/)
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
