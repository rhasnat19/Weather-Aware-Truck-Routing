import { describe, expect, it } from 'vitest'
import { dotted } from './textParts'

describe('dotted', () => {
  it('keeps each value whole and lets the line break only after a dot', () => {
    const parts = dotted(['Mon', '293 mi', '4 h 39 m'])

    expect(parts).toEqual([{ keep: 'Mon ·' }, ' ', { keep: '293 mi ·' }, ' ', { keep: '4 h 39 m' }])
  })
})
