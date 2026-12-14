import type { components } from '../../../api/schema'
import { assertNever } from '../../../utils/assertNever'
import { formatDuration, formatMiles } from '../../../utils/format'
import {
  NO_FORECAST,
  RISK_LEVELS,
  RISKY_LEVELS,
  riskDisplay,
  type RiskLevel,
} from '../../../utils/riskDisplay'

type RoutePlan = components['schemas']['RoutePlan']
type RouteOption = components['schemas']['RouteOption']
type Recommendation = components['schemas']['Recommendation']
type MilesByLevel = components['schemas']['MilesByLevel']

export type RouteBadgeKind = 'best' | 'leastExposure' | 'avoid' | 'choice'

export interface RouteBadge {
  kind: RouteBadgeKind
  label: string
}

const ORDINALS = ['1st', '2nd', '3rd']

function ordinal(rank: number): string {
  return ORDINALS[rank - 1] ?? `${rank}th`
}

/** The card's chip, from the API's verdict, the route's No Travel miles and its rank. */
export function routeBadge(route: RouteOption, recommendation: Recommendation): RouteBadge {
  if (route.id === recommendation.route_id) {
    switch (recommendation.status) {
      case 'recommended':
        return { kind: 'best', label: 'Recommended' }
      case 'provisional':
        return { kind: 'best', label: 'Leads for now' }
      case 'no_clear_route':
        return { kind: 'leastExposure', label: 'Least exposure' }
      default:
        return assertNever(recommendation.status)
    }
  }
  if (route.miles_by_level.no_travel > 0) {
    return { kind: 'avoid', label: `Avoid · ${riskDisplay('no_travel').label}` }
  }
  return { kind: 'choice', label: `${ordinal(route.rank)} choice` }
}

export type ExtraDriveTime =
  | { kind: 'fastest' }
  | { kind: 'underAMinute' } // behind the API's fastest route by less than half a minute
  | { kind: 'longer'; duration: string }

/** One rule for the card and the verdict, so neither ever says "0 min". */
export function extraDriveTime(isFastest: boolean, extraSeconds: number): ExtraDriveTime {
  if (isFastest) return { kind: 'fastest' }
  if (Math.round(extraSeconds / 60) < 1) return { kind: 'underAMinute' }
  return { kind: 'longer', duration: formatDuration(extraSeconds) }
}

/** `+35 min`, or `+<1 min` when the gap rounds to zero minutes. */
export function extraLabel(extra: Exclude<ExtraDriveTime, { kind: 'fastest' }>): string {
  return extra.kind === 'underAMinute' ? '+<1 min' : `+${extra.duration}`
}

/** `Fastest`, or the extra drive time against the API's fastest route: `+35 min`. */
export function timeVsFastest(
  route: RouteOption,
  plan: RoutePlan,
): { fastest: boolean; label: string } | null {
  const { recommendation } = plan
  if (route.id === recommendation.fastest_route_id) return { fastest: true, label: 'Fastest' }
  let extraSeconds = recommendation.extra_travel_time_s
  if (route.id !== recommendation.route_id) {
    const fastest = plan.routes.find((option) => option.id === recommendation.fastest_route_id)
    if (!fastest) return null
    extraSeconds = route.travel_time_s - fastest.travel_time_s
  }
  const extra = extraDriveTime(false, extraSeconds)
  return extra.kind === 'fastest' ? null : { fastest: false, label: extraLabel(extra) }
}

/** Text alternative for the risk strip: `Risk along the route: Low 192.6 mi, High 50 mi`. */
export function riskSummary(miles: MilesByLevel): string {
  const parts = RISK_LEVELS.filter((level) => miles[level] > 0).map(
    (level) => `${riskDisplay(level).label} ${formatMiles(miles[level])}`,
  )
  if (miles.unknown > 0) parts.push(`${NO_FORECAST.label} ${formatMiles(miles.unknown)}`)
  return `Risk along the route: ${parts.join(', ')}`
}

export interface RiskyLevelMiles {
  level: RiskLevel
  text: string // `High 25 mi`
  fill: string
}

// Unknown miles are never called calm: clearInForecast qualifies the claim, noForecast makes none.
export type RiskyMiles =
  | { kind: 'levels'; levels: RiskyLevelMiles[]; summary: string }
  | { kind: 'clear' | 'clearInForecast'; summary: string }
  | { kind: 'noForecast'; summary: null }

/** The Severe, High and No Travel miles a route has, in the cards' order, and a sentence for screen readers. */
export function riskyMiles(miles: MilesByLevel): RiskyMiles {
  const levels = RISKY_LEVELS.filter((level) => miles[level] > 0).map((level) => {
    const display = riskDisplay(level)
    return { level, text: `${display.label} ${formatMiles(miles[level])}`, fill: display.fill }
  })
  if (levels.length > 0) {
    const summary = `Miles above Moderate: ${levels.map((level) => level.text).join(', ')}`
    return { kind: 'levels', levels, summary }
  }
  if (RISK_LEVELS.every((level) => miles[level] === 0)) return { kind: 'noForecast', summary: null }
  if (miles.unknown > 0) {
    return { kind: 'clearInForecast', summary: 'No miles above Moderate in the forecast' }
  }
  return { kind: 'clear', summary: 'No miles above Moderate' }
}

export interface StripRun {
  startMile: number
  endMile: number
  fill: string
}

/** Checkpoint spans as strip runs; neighbours with the same level merge, so no seams show between them. */
export function stripRuns(route: RouteOption): StripRun[] {
  const runs: StripRun[] = []
  for (const checkpoint of route.checkpoints) {
    const { span_start_mile: start, span_end_mile: end } = checkpoint
    if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) continue
    const fill = riskDisplay(checkpoint.risk_level).strip
    const last = runs.at(-1)
    if (last && last.fill === fill && last.endMile === start) {
      runs[runs.length - 1] = { ...last, endMile: end }
    } else {
      runs.push({ startMile: start, endMile: end, fill })
    }
  }
  return runs
}

/** A short note when fewer than three routes came back; null otherwise. */
export function fewRoutesNote(count: number): string | null {
  if (count === 1) return 'Only one truck route was found for this trip.'
  if (count === 2) return 'Only two truck routes were found for this trip.'
  return null
}
