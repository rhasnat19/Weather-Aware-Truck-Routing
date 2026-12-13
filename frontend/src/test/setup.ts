import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

// findBy and waitFor wait up to 10 s (1 s by default), so a slow runner is not read as a missing element.
configure({ asyncUtilTimeout: 10_000 })

// Vitest globals are off, so Testing Library's automatic cleanup never registers.
afterEach(() => {
  cleanup()
})

class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}

function matchMediaStub(query: string): MediaQueryList {
  return {
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }
}

// In beforeEach because `unstubGlobals` resets stubbed globals before every test.
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', ResizeObserverStub)
  vi.stubGlobal('matchMedia', matchMediaStub)
  vi.stubGlobal('scrollTo', () => {})
})
