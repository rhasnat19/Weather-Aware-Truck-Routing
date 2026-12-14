import type { components } from '../../../api/schema'
import { assertNever } from '../../../utils/assertNever'
import {
  formatAverageRisk,
  formatDuration,
  formatMiles,
  formatTime,
  formatWeekday,
} from '../../../utils/format'
import { NO_FORECAST, riskDisplay } from '../../../utils/riskDisplay'
import { firstName } from './driverName'
import { extraDriveTime, extraLabel, type ExtraDriveTime } from './routeSummary'
import { dotted, type TextPart } from './textParts'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']
type Recommendation = components['schemas']['Recommendation']
type DecidedBy = components['schemas']['DecidedBy']

export interface Criterion {
  label: string // as a figure card label: `Severe miles`
  inSentence: string // inside "Chosen on …": `severe miles`
  format: (value: number) => string
}

const NO_TRAVEL = riskDisplay('no_travel').label

export function criterion(decidedBy: DecidedBy): Criterion {
  const miles = (value: number) => formatMiles(value)
  switch (decidedBy) {
    case 'no_travel_miles':
      // The level's name stays capitalised so it does not read as "miles without travel".
      return { label: `${NO_TRAVEL} miles`, inSentence: `${NO_TRAVEL} miles`, format: miles }
    case 'severe_miles':
      return { label: 'Severe miles', inSentence: 'severe miles', format: miles }
    case 'high_miles':
      return { label: 'High miles', inSentence: 'high miles', format: miles }
    case 'average_risk':
      return { label: 'Average risk', inSentence: 'average risk', format: formatAverageRisk }
    case 'travel_time':
      return { label: 'Travel time', inSentence: 'travel time', format: formatDuration }
    case 'provider_order':
      return {
        label: 'Provider order',
        inSentence: 'provider order',
        format: (value) => `option ${Math.round(value)}`,
      }
    default:
      return assertNever(decidedBy)
  }
}

interface Comparison {
  criterion: Criterion
  winner: string | null // null: that route has no forecast, so it has no value on the criterion
  runnerUp: string | null
  runnerUpRouteId: string
}

/** The deciding criterion and both routes' values; null only when there is no second route. */
function comparisonOf(recommendation: Recommendation): Comparison | null {
  const {
    decided_by: decidedBy,
    winner_value: winner,
    runner_up_value: runnerUp,
    runner_up_route_id: runnerUpRouteId,
  } = recommendation
  if (decidedBy === null || runnerUpRouteId === null) return null
  const by = criterion(decidedBy)
  return {
    criterion: by,
    winner: winner === null ? null : by.format(winner),
    runnerUp: runnerUp === null ? null : by.format(runnerUp),
    runnerUpRouteId,
  }
}

export interface VerdictFigure {
  slot: 'comparison' | 'extraTime' | 'arrives' // stable across re-plans, unlike the label
  label: string
  value: string
  sub: readonly TextPart[]
}

export interface VerdictCopy {
  title: string
  text: string
  figures: VerdictFigure[]
}

const ONLY_ROUTE = 'It is the only truck route found for this trip.'

/** `Take Route B, Jordan.`, per the API's status; the driver's first name is left out when blank. */
export function verdictTitle(recommendation: Recommendation, driverName: string): string {
  const name = firstName(driverName)
  const greet = name ? `, ${name}` : ''
  const routeId = recommendation.route_id
  switch (recommendation.status) {
    case 'recommended':
      return `Take Route ${routeId}${greet}.`
    case 'provisional':
      return `Route ${routeId} leads for now${greet}.`
    case 'no_clear_route':
      return `Hold on${greet}. No route is clear.`
    default:
      return assertNever(recommendation.status)
  }
}

/** The recommended route against the API's fastest route, by the same rule as its card. */
function extraOf(recommendation: Recommendation): ExtraDriveTime {
  return extraDriveTime(
    recommendation.route_id === recommendation.fastest_route_id,
    recommendation.extra_travel_time_s,
  )
}

function timeText(recommendation: Recommendation): string {
  const extra = extraOf(recommendation)
  const fastest = `Route ${recommendation.fastest_route_id}, the fastest`
  switch (extra.kind) {
    case 'fastest':
      return 'It is also the fastest option.'
    case 'underAMinute':
      return `It has about the same drive time as ${fastest}.`
    case 'longer':
      return `It takes ${extra.duration} longer than ${fastest}.`
    default:
      return assertNever(extra)
  }
}

/** `It still crosses 25 mi of Severe and 12 mi of High weather.`, from the API's miles; '' when it crosses neither. */
function stillCrosses(route: RouteOption): string {
  const crossed = (['severe', 'high'] as const)
    .filter((level) => route.miles_by_level[level] > 0)
    .map((level) => `${formatMiles(route.miles_by_level[level])} of ${riskDisplay(level).label}`)
  return crossed.length === 0 ? '' : `It still crosses ${crossed.join(' and ')} weather.`
}

function chosenText(
  recommendation: Recommendation,
  route: RouteOption,
  comparison: Comparison | null,
): string {
  if (comparison === null) return [ONLY_ROUTE, stillCrosses(route)].filter(Boolean).join(' ')
  const { criterion: by, winner, runnerUp, runnerUpRouteId } = comparison
  const ours = winner ?? 'no forecast yet'
  const chosen =
    runnerUp === null
      ? `Chosen on ${by.inSentence}: ${ours}. Route ${runnerUpRouteId} has no forecast yet.`
      : `Chosen on ${by.inSentence}: ${ours} against ${runnerUp} on Route ${runnerUpRouteId}.`
  return [chosen, timeText(recommendation), stillCrosses(route)].filter(Boolean).join(' ')
}

function text(
  recommendation: Recommendation,
  route: RouteOption,
  comparison: Comparison | null,
): string {
  const { status } = recommendation
  switch (status) {
    case 'recommended':
      return chosenText(recommendation, route, comparison)
    case 'provisional': {
      const unknown = `${formatMiles(route.miles_by_level.unknown)} of this route has no forecast yet`
      const why =
        comparison === null
          ? `${unknown}.`
          : `${unknown}, so the ranking covers only the forecast part.`
      return `${why} ${chosenText(recommendation, route, comparison)} Plan again closer to departure.`
    }
    case 'no_clear_route': {
      const miles = formatMiles(route.miles_by_level.no_travel)
      const crosses =
        comparison === null
          ? `The only truck route found crosses ${NO_TRAVEL} weather at this departure time (${miles}).`
          : `Every route crosses ${NO_TRAVEL} weather at this departure time. Route ${route.id} has the least (${miles}).`
      return `${crosses} A later departure may clear it.`
    }
    default:
      return assertNever(status)
  }
}

function figures(
  recommendation: Recommendation,
  route: RouteOption,
  comparison: Comparison | null,
): VerdictFigure[] {
  const extra = extraOf(recommendation)
  const extraTime: VerdictFigure =
    extra.kind === 'fastest'
      ? {
          slot: 'extraTime',
          label: 'Extra drive time',
          value: 'None',
          sub: [comparison === null ? 'The only route found' : 'Also the fastest route'],
        }
      : {
          slot: 'extraTime',
          label: 'Extra drive time',
          value: extraLabel(extra),
          sub: [`vs Route ${recommendation.fastest_route_id}, the fastest`],
        }
  const arrives: VerdictFigure = {
    slot: 'arrives',
    label: 'Arrives',
    value: formatTime(route.arrival_time),
    sub: dotted([
      formatWeekday(route.arrival_time),
      formatMiles(route.distance_miles, { whole: true }),
      formatDuration(route.travel_time_s),
    ]),
  }
  if (comparison === null) return [extraTime, arrives]
  const decidedBy: VerdictFigure = {
    slot: 'comparison',
    label: comparison.criterion.label,
    value: comparison.winner ?? NO_FORECAST.label,
    sub: [
      `Route ${comparison.runnerUpRouteId}: `,
      { keep: comparison.runnerUp ?? NO_FORECAST.label },
    ],
  }
  return [decidedBy, extraTime, arrives]
}

/** Title, explanation and figure cards for the recommended route, worded per the API's status. */
export function verdictCopy(plan: RoutePlan, route: RouteOption, driverName: string): VerdictCopy {
  const { recommendation } = plan
  const comparison = comparisonOf(recommendation)
  return {
    title: verdictTitle(recommendation, driverName),
    text: text(recommendation, route, comparison),
    figures: figures(recommendation, route, comparison),
  }
}
