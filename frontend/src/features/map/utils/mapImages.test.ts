import { describe, expect, it } from 'vitest'
import { dashedRingImage, transparentPixel } from './mapImages'

function pixel(image: { width: number; data: Uint8Array }, x: number, y: number): number[] {
  const offset = (y * image.width + x) * 4
  return [...image.data.slice(offset, offset + 4)]
}

describe('map images', () => {
  it('stands in for a missing sprite with one transparent pixel', () => {
    expect(transparentPixel()).toEqual({ width: 1, height: 1, data: new Uint8Array(4) })
  })

  it('draws a filled disc with a dashed ring at the requested pixel ratio', () => {
    const image = dashedRingImage({
      diameter: 11,
      stroke: 1.5,
      dashes: 6,
      ringColor: '#A3B1AA',
      fillColor: '#0F1613',
      pixelRatio: 2,
    })

    expect(image.width).toBe(22)
    expect(image.data).toHaveLength(22 * 22 * 4)
    expect(pixel(image, 11, 11)).toEqual([0x0f, 0x16, 0x13, 255])
    expect(pixel(image, 0, 0)[3]).toBe(0)
    // Walking round the ring passes through both dashes and gaps.
    const ring = Array.from({ length: 48 }, (_, step) => {
      const angle = (step / 48) * 2 * Math.PI
      const x = Math.round(11 + Math.cos(angle) * 9.5)
      const y = Math.round(11 + Math.sin(angle) * 9.5)
      return pixel(image, x, y)[0]
    })
    expect(ring).toContain(0xa3)
    expect(ring.some((red) => red !== undefined && red < 0x40)).toBe(true)
  })

  it('rejects a colour it cannot read', () => {
    expect(() =>
      dashedRingImage({
        diameter: 4,
        stroke: 1,
        dashes: 2,
        ringColor: 'grey',
        fillColor: '#000000',
        pixelRatio: 1,
      }),
    ).toThrow('#rrggbb')
  })
})
