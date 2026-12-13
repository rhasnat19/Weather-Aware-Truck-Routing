import { describe, expect, it } from 'vitest'
import { theme } from './theme'

describe('theme', () => {
  it('is a single dark colour scheme with CSS variables', () => {
    expect(Object.keys(theme.colorSchemes)).toEqual(['dark'])
    expect(theme.palette.mode).toBe('dark')
    expect(theme.vars.palette.background.default).toMatch(/^var\(--mui-palette-background-default/)
  })

  it('uses the self-hosted Inter and Oswald variable fonts', () => {
    expect(theme.typography.fontFamily).toMatch(/^"Inter Variable"/)
    expect(theme.typography.h1.fontFamily).toMatch(/^"Oswald Variable"/)
    expect(theme.typography.display.fontFamily).toMatch(/^"Oswald Variable"/)
  })

  it('keeps raw risk colours on the theme for the map and the shared risk mapping', () => {
    for (const level of ['low', 'moderate', 'high', 'severe', 'no_travel'] as const) {
      expect(theme.risk[level].fill).toMatch(/^#[0-9A-F]{6}$/i)
      expect(theme.risk[level].onFill).toMatch(/^#[0-9A-F]{6}$/i)
    }
    expect(theme.risk.low.heatOpacity).toBe(0)
  })

  it('tints no-forecast heat cells at 0.6, chosen in Chrome over 0.45 so they stand out on the dark basemap', () => {
    expect(theme.risk.noForecast.heatOpacity).toBe(0.6)
  })

  it('exposes the design tokens as palette paths that sx can resolve', () => {
    expect(theme.palette.surface.inner).toBe('#17211D')
    expect(theme.palette.text.heading).toBe('#F2F5F3')
    expect(theme.vars.palette.surface.inner).toMatch(/^var\(--mui-palette-surface-inner/)
  })
})
