import type { components } from '../api/schema'
import { theme } from '../theme'
import { assertNever } from './assertNever'

export type RiskLevel = components['schemas']['RiskLevel']

// Index = the 0–4 value used by HeatCell.levels and average_risk.
export const RISK_LEVELS = [
  'low',
  'moderate',
  'high',
  'severe',
  'no_travel',
] as const satisfies readonly RiskLevel[]

/** The levels counted as "miles in risky weather", in the route cards' order. */
export const RISKY_LEVELS = ['severe', 'high', 'no_travel'] as const satisfies readonly RiskLevel[]

export interface RiskDisplay {
  level: RiskLevel | null
  index: number // -1 for no forecast
  label: string
  fill: string
  onFill: string
  borderStyle: 'solid' | 'dashed'
  borderColor: string
  strip: string
  line: string
  heat: string // the heat-cell colour; no forecast is a grey tint, never clear
  heatOpacity: number // before the cell's fade; 0 = left clear
}

const { risk } = theme

function levelDisplay(level: RiskLevel): RiskDisplay {
  const tokens = risk[level]
  const base = {
    level,
    index: RISK_LEVELS.indexOf(level),
    fill: tokens.fill,
    onFill: tokens.onFill,
    borderStyle: 'solid' as const,
    borderColor: tokens.fill,
    strip: tokens.fill,
    line: tokens.fill,
    heat: tokens.fill,
    heatOpacity: tokens.heatOpacity,
  }
  switch (level) {
    case 'low':
      return { ...base, label: 'Low' }
    case 'moderate':
      return { ...base, label: 'Moderate' }
    case 'high':
      return { ...base, label: 'High' }
    case 'severe':
      return { ...base, label: 'Severe' }
    case 'no_travel':
      return { ...base, label: 'No Travel' }
    default:
      return assertNever(level)
  }
}

export const NO_FORECAST: RiskDisplay = {
  level: null,
  index: -1,
  label: 'No forecast',
  fill: 'transparent',
  onFill: risk.noForecast.text,
  borderStyle: 'dashed',
  borderColor: risk.noForecast.border,
  strip: risk.noForecast.strip,
  line: risk.noForecast.line,
  heat: risk.noForecast.line,
  heatOpacity: risk.noForecast.heatOpacity,
}

export const ZERO_VALUE_DOT = risk.zeroDot

const DISPLAYS: Record<RiskLevel, RiskDisplay> = {
  low: levelDisplay('low'),
  moderate: levelDisplay('moderate'),
  high: levelDisplay('high'),
  severe: levelDisplay('severe'),
  no_travel: levelDisplay('no_travel'),
}

export const RISK_LEGEND: readonly RiskDisplay[] = [
  ...RISK_LEVELS.map((level) => DISPLAYS[level]),
  NO_FORECAST,
]

export function riskDisplay(level: RiskLevel | null): RiskDisplay {
  return level === null ? NO_FORECAST : DISPLAYS[level]
}

export function riskDisplayAt(index: number | null): RiskDisplay {
  if (index === null) return NO_FORECAST
  const level = RISK_LEVELS[index]
  return level === undefined ? NO_FORECAST : DISPLAYS[level]
}
