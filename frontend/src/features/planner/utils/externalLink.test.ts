import { describe, expect, it } from 'vitest'
import { safeExternalUrl } from './externalLink'

describe('safeExternalUrl', () => {
  it('keeps http and https addresses', () => {
    expect(safeExternalUrl('https://open-meteo.com/')).toBe('https://open-meteo.com/')
    expect(safeExternalUrl('http://example.org/a?b=1')).toBe('http://example.org/a?b=1')
  })

  it('refuses script and data URLs and anything unparseable', () => {
    expect(safeExternalUrl('javascript:alert(1)')).toBeNull()
    expect(safeExternalUrl('data:text/html,<p>x</p>')).toBeNull()
    expect(safeExternalUrl('not a url')).toBeNull()
  })
})
