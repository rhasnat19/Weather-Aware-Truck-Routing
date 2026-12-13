import { describe, expect, it } from 'vitest'
import { theme } from '../theme'
import {
  NO_FORECAST,
  RISK_LEGEND,
  RISK_LEVELS,
  RISKY_LEVELS,
  riskDisplay,
  riskDisplayAt,
  ZERO_VALUE_DOT,
} from './riskDisplay'

type Rgb = [number, number, number]

function rgb(hex: string): Rgb {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((start) => parseInt(hex.slice(start, start + 2), 16))
  return [r, g, b]
}

/** `hex` drawn at `opacity` over `under`, composited in sRGB as browsers do. */
function blend(hex: string, under: string, opacity: number): Rgb {
  const top = rgb(hex)
  const bottom = rgb(under)
  return [0, 1, 2].map((i) => opacity * (top[i] ?? 0) + (1 - opacity) * (bottom[i] ?? 0)) as Rgb
}

/** WCAG relative luminance. */
function luminance([r, g, b]: Rgb): number {
  const [lr, lg, lb] = [r, g, b].map((value) => {
    const channel = value / 255
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * (lr ?? 0) + 0.7152 * (lg ?? 0) + 0.0722 * (lb ?? 0)
}

/** WCAG contrast ratio between a blended colour and a `#RRGGBB` background. */
function contrast(colour: Rgb, background: string): number {
  const [high, low] = [luminance(colour), luminance(rgb(background))].toSorted((a, b) => b - a)
  return ((high ?? 0) + 0.05) / ((low ?? 0) + 0.05)
}

describe('riskDisplay', () => {
  it.each([
    ['low', 'Low'],
    ['moderate', 'Moderate'],
    ['high', 'High'],
    ['severe', 'Severe'],
    ['no_travel', 'No Travel'],
  ] as const)('labels %s as "%s" and draws it with its theme colours', (level, label) => {
    const display = riskDisplay(level)
    expect(display.label).toBe(label)
    expect(display.fill).toBe(theme.risk[level].fill)
    expect(display.onFill).toBe(theme.risk[level].onFill)
    expect(display.line).toBe(theme.risk[level].fill)
    expect(display.strip).toBe(theme.risk[level].fill)
    expect(display.heatOpacity).toBe(theme.risk[level].heatOpacity)
    expect(display.borderStyle).toBe('solid')
  })

  it('shows a missing forecast as a dashed "No forecast" badge, never a colour alone', () => {
    const display = riskDisplay(null)
    expect(display).toBe(NO_FORECAST)
    expect(display.label).toBe('No forecast')
    expect(display.fill).toBe('transparent')
    expect(display.borderStyle).toBe('dashed')
    expect(display.borderColor).toBe(theme.risk.noForecast.border)
    expect(display.strip).toBe(theme.risk.noForecast.strip)
    expect(display.line).toBe(theme.risk.noForecast.line)
  })

  it('tints a no-forecast heat cell visibly against the map canvas, yet less strongly than Moderate', () => {
    const canvas = theme.palette.map.canvas
    const moderate = riskDisplay('moderate')
    const tint = contrast(blend(NO_FORECAST.heat, canvas, NO_FORECAST.heatOpacity), canvas)
    // 1.5:1 is a deliberate floor: the earlier 0.45 tint (1.40:1) was too faint to read as "not clear".
    expect(tint).toBeGreaterThanOrEqual(1.5)
    expect(contrast(blend(NO_FORECAST.heat, canvas, 0.45), canvas)).toBeLessThan(1.5)
    expect(tint).toBeLessThan(contrast(blend(moderate.heat, canvas, moderate.heatOpacity), canvas))
    expect(NO_FORECAST.heat).toBe(theme.risk.noForecast.line)
    expect(riskDisplay('severe').heat).toBe(riskDisplay('severe').fill)
  })

  it('counts Severe, High and No Travel as risky, in that order', () => {
    expect(RISKY_LEVELS.map((level) => riskDisplay(level).label)).toEqual([
      'Severe',
      'High',
      'No Travel',
    ])
  })

  it('leaves Low clear on the heatmap and grows opacity with the level', () => {
    const opacities = RISK_LEVELS.map((level) => riskDisplay(level).heatOpacity)
    expect(opacities[0]).toBe(0)
    expect(opacities.toSorted((a, b) => a - b)).toEqual(opacities)
  })

  it('maps the 0–4 heat-cell numbers in level order, and null or out-of-range to no forecast', () => {
    RISK_LEVELS.forEach((level, index) => {
      expect(riskDisplayAt(index).level).toBe(level)
      expect(riskDisplay(level).index).toBe(index)
    })
    expect(riskDisplayAt(null)).toBe(NO_FORECAST)
    expect(riskDisplayAt(7)).toBe(NO_FORECAST)
  })

  it('lists the legend as the five levels, then "No forecast"', () => {
    expect(RISK_LEGEND.map((entry) => entry.label)).toEqual([
      'Low',
      'Moderate',
      'High',
      'Severe',
      'No Travel',
      'No forecast',
    ])
  })

  it('returns literal colours that a WebGL map can use', () => {
    for (const entry of RISK_LEGEND) {
      expect(entry.line).toMatch(/^#[0-9A-F]{6}$/i)
      expect(entry.line).not.toContain('var(')
    }
    expect(ZERO_VALUE_DOT).toMatch(/^#[0-9A-F]{6}$/i)
  })
})
