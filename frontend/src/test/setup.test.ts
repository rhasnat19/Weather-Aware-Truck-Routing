import { describe, expect, it } from 'vitest'

// unstubGlobals resets stubs before every test, so the setup must reinstall them each time.
describe('test setup', () => {
  it('provides the browser APIs MUI and the map need in the first test of a file', () => {
    expect(window.matchMedia('(min-width: 600px)').matches).toBe(false)
    expect(typeof ResizeObserver).toBe('function')
  })

  it('still provides them in the next test', () => {
    expect(typeof window.matchMedia).toBe('function')
    expect(() => new ResizeObserver(() => {}).observe(document.body)).not.toThrow()
  })
})
