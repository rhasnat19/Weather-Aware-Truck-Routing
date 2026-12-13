import { describe, expect, it } from 'vitest'
import type { components } from '../../../api/schema'
import { planProvisional } from '../../../test/fixtures/planProvisional'
import { planRecommended } from '../../../test/fixtures/planRecommended'
import { planSparse } from '../../../test/fixtures/planSparse'
import {
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatWeekdayTime,
} from '../../../utils/format'
import { ROUTE_POPUP_CLASS, buildRoutePopup } from './routePopup'

type RouteOption = components['schemas']['RouteOption']

const ATTACK = '<img src=x onerror=alert(1)>'

function firstRoute(routes: RouteOption[]): RouteOption {
  const [route] = routes
  if (!route) throw new Error('The fixture has no routes')
  return route
}

const part = (popup: HTMLElement, key: keyof typeof ROUTE_POPUP_CLASS) =>
  popup.querySelector(`.${ROUTE_POPUP_CLASS[key]}`)

describe('buildRoutePopup', () => {
  it('shows the route’s name, rank, distance, drive time and arrival as the API sent them', () => {
    const route = firstRoute(planRecommended.routes)
    const count = planRecommended.routes.length
    expect(route.name).not.toBeNull()

    const popup = buildRoutePopup(route, count, 'UTC')

    expect(part(popup, 'title')?.textContent).toBe(`Route ${route.id} · ${route.name}`)
    expect(part(popup, 'rank')?.textContent).toBe(`Ranked ${route.rank} of ${count}`)
    expect(part(popup, 'facts')?.textContent).toBe(
      `${formatMiles(route.distance_miles, { whole: true })} · ${formatDuration(route.travel_time_s)} · arrives ${formatWeekdayTime(route.arrival_time, 'UTC')}`,
    )
  })

  it('keeps each fact whole, so the line wraps only between distance, time and arrival', () => {
    const route = firstRoute(planRecommended.routes)

    const facts = [
      ...buildRoutePopup(route, 3, 'UTC').querySelectorAll(`.${ROUTE_POPUP_CLASS.fact}`),
    ]

    expect(facts.map((fact) => fact.textContent)).toEqual([
      formatMiles(route.distance_miles, { whole: true }),
      formatDuration(route.travel_time_s),
      `arrives ${formatWeekdayTime(route.arrival_time, 'UTC')}`,
    ])
  })

  it('lists Severe, High and No Travel miles with their level, dimming zero values', () => {
    const route = firstRoute(planRecommended.routes)

    const items = [...buildRoutePopup(route, 3).querySelectorAll(`.${ROUTE_POPUP_CLASS.risk}`)]

    const { severe, high, no_travel: noTravel } = route.miles_by_level
    expect(items.map((item) => item.textContent)).toEqual([
      `Severe ${formatMiles(severe)}`,
      `High ${formatMiles(high)}`,
      `No Travel ${formatMiles(noTravel)}`,
    ])
    expect(items.map((item) => item.getAttribute('data-level'))).toEqual([
      'severe',
      'high',
      'no_travel',
    ])
    expect(items.map((item) => item.hasAttribute('data-zero'))).toEqual([
      severe <= 0,
      high <= 0,
      noTravel <= 0,
    ])
  })

  it('shows the route’s average risk as the API sent it, and leaves it out when there is none', () => {
    const route = firstRoute(planRecommended.routes)
    if (route.average_risk === null) throw new Error('The fixture route needs an average risk')

    expect(part(buildRoutePopup(route, 3), 'averageRisk')?.textContent).toBe(
      `Average risk ${formatAverageRisk(route.average_risk)} (0–4)`,
    )
    expect(part(buildRoutePopup({ ...route, average_risk: null }, 3), 'averageRisk')).toBeNull()
  })

  it('notes the miles with no forecast only when there are some', () => {
    const unknown = planProvisional.routes.find((route) => route.miles_by_level.unknown > 0)
    const known = planRecommended.routes.find((route) => route.miles_by_level.unknown === 0)
    if (!unknown || !known)
      throw new Error('The fixtures need routes with and without unknown miles')

    expect(part(buildRoutePopup(unknown, 3), 'unknown')?.textContent).toBe(
      `No forecast for ${formatMiles(unknown.miles_by_level.unknown)}`,
    )
    expect(part(buildRoutePopup(known, 3), 'unknown')).toBeNull()
  })

  it('uses "Route A" alone when the route has no name, and drops the rank for a single route', () => {
    const route = firstRoute(planSparse.routes)
    expect(planSparse.routes).toHaveLength(1)
    expect(route.name).toBeNull()

    const popup = buildRoutePopup(route, planSparse.routes.length)

    expect(part(popup, 'title')?.textContent).toBe(`Route ${route.id}`)
    expect(part(popup, 'rank')).toBeNull()
  })

  it('renders a hostile route name as text, creating no elements from it', () => {
    const route = { ...firstRoute(planRecommended.routes), name: ATTACK }

    const popup = buildRoutePopup(route, 3)

    expect(popup.querySelector('img')).toBeNull()
    expect(part(popup, 'title')?.textContent).toBe(`Route ${route.id} · ${ATTACK}`)
  })
})
