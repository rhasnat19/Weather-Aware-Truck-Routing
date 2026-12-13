import type { components } from '../../../api/schema'
import {
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatWeekdayTime,
} from '../../../utils/format'
import { RISKY_LEVELS, riskDisplay } from '../../../utils/riskDisplay'
import { textElement } from './popupText'

type RouteOption = components['schemas']['RouteOption']

/** Class names the map container styles through child selectors. */
export const ROUTE_POPUP_CLASS = {
  root: 'route-popup',
  title: 'route-popup__title',
  rank: 'route-popup__rank',
  facts: 'route-popup__facts',
  fact: 'route-popup__fact',
  averageRisk: 'route-popup__average-risk',
  riskTitle: 'route-popup__risk-title',
  risks: 'route-popup__risks',
  risk: 'route-popup__risk',
  dot: 'route-popup__dot',
  unknown: 'route-popup__unknown',
} as const

/** A route's summary as the API sent it: name, rank, distance, time, arrival and risky miles. */
export function buildRoutePopup(
  route: RouteOption,
  routeCount: number,
  timeZone?: string,
): HTMLElement {
  const root = document.createElement('div')
  root.className = ROUTE_POPUP_CLASS.root
  const title = route.name ? `Route ${route.id} · ${route.name}` : `Route ${route.id}`
  root.append(textElement('p', ROUTE_POPUP_CLASS.title, title))
  if (routeCount > 1) {
    root.append(textElement('p', ROUTE_POPUP_CLASS.rank, `Ranked ${route.rank} of ${routeCount}`))
  }
  const facts = textElement('p', ROUTE_POPUP_CLASS.facts, '')
  // Each fact stays whole, so a narrow popup wraps only between them.
  const factTexts = [
    formatMiles(route.distance_miles, { whole: true }),
    formatDuration(route.travel_time_s),
    `arrives ${formatWeekdayTime(route.arrival_time, timeZone)}`,
  ]
  for (const [index, text] of factTexts.entries()) {
    if (index > 0) facts.append(document.createTextNode(' · '))
    facts.append(textElement('span', ROUTE_POPUP_CLASS.fact, text))
  }
  root.append(facts)
  // One of the ranking's criteria, 0 (all Low) to 4 (all No Travel); null when nothing has a forecast.
  if (route.average_risk !== null) {
    root.append(
      textElement(
        'p',
        ROUTE_POPUP_CLASS.averageRisk,
        `Average risk ${formatAverageRisk(route.average_risk)} (0–4)`,
      ),
    )
  }

  root.append(textElement('p', ROUTE_POPUP_CLASS.riskTitle, 'Miles in risky weather'))
  const risks = document.createElement('ul')
  risks.className = ROUTE_POPUP_CLASS.risks
  for (const level of RISKY_LEVELS) {
    const miles = route.miles_by_level[level]
    const item = textElement('li', ROUTE_POPUP_CLASS.risk, '')
    const dot = textElement('span', ROUTE_POPUP_CLASS.dot, '')
    dot.setAttribute('aria-hidden', 'true')
    item.dataset.level = level
    // Zero miles are dimmed, as on the route cards.
    if (miles <= 0) item.dataset.zero = ''
    item.append(dot, document.createTextNode(`${riskDisplay(level).label} ${formatMiles(miles)}`))
    risks.append(item)
  }
  root.append(risks)

  const unknown = route.miles_by_level.unknown
  if (unknown > 0) {
    root.append(
      textElement('p', ROUTE_POPUP_CLASS.unknown, `No forecast for ${formatMiles(unknown)}`),
    )
  }
  return root
}
