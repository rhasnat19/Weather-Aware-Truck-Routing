import { describe, expect, it } from 'vitest'
import { shiftInside } from './popupFit'

// The phone sheet's map box, measured in Chrome at 360 × 780.
const map = { left: 46, top: 375, right: 314, bottom: 652 }

describe('shiftInside', () => {
  it('leaves a popup that already fits where it is', () => {
    expect(shiftInside({ left: 60, top: 400, right: 290, bottom: 600 }, map)).toEqual([0, 0])
  })

  it('moves a popup hanging past the bottom up, and one past the right edge left', () => {
    expect(shiftInside({ left: 146, top: 525, right: 382, bottom: 731 }, map)).toEqual([-76, -87])
  })

  it('moves a popup hanging past the top or left edge down and right', () => {
    expect(shiftInside({ left: 30, top: 360, right: 260, bottom: 560 }, map)).toEqual([24, 23])
  })
})
