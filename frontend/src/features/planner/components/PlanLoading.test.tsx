import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderWithProviders } from '../../../test/renderWithProviders'
import { LONG_TRIP_NOTICE_AFTER_MS, PlanLoading, WAKE_NOTICE_AFTER_MS } from './PlanLoading'

describe('PlanLoading', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('waits longer than the API’s 20 s plan budget before saying the server may be waking up', () => {
    expect(WAKE_NOTICE_AFTER_MS).toBeGreaterThan(20_000)
  })

  it('waits at least 5 s before the long-trip note, as a short trip’s plan shows in under 5 s', () => {
    expect(LONG_TRIP_NOTICE_AFTER_MS).toBeGreaterThanOrEqual(5_000)
    expect(LONG_TRIP_NOTICE_AFTER_MS).toBeLessThan(WAKE_NOTICE_AFTER_MS)
  })

  it('starts its two timers on mount and clears both on unmount', () => {
    vi.useFakeTimers()
    const before = vi.getTimerCount()

    const { unmount } = renderWithProviders(<PlanLoading />)
    expect(vi.getTimerCount()).toBe(before + 2)

    unmount()
    expect(vi.getTimerCount()).toBe(before)
  })
})
